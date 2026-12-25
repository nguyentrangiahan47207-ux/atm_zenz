"""
atm_core.py — Lõi nghiệp vụ mô phỏng ATM (ZenATM v4-final)

Tách biệt hoàn toàn khỏi tầng giao diện để dễ kiểm thử độc lập (TC01–TC22).
Cấu trúc dữ liệu trọng tâm:
- dict  : accounts[so_the] — tra cứu hồ sơ tài khoản trung bình O(1)
- list  : history          — nhật ký chỉ ghi thêm (append-only), giữ dấu vết đối soát
- stack : undo_stack       — hoàn tác giao dịch mới nhất trước (LIFO), lưu tham chiếu cùng đối tượng
- deque : mini (maxlen=5)  — sao kê mini tự đẩy bản ghi cũ nhất ra ngoài trong O(1)
- heap  : heapq.nlargest   — trích xuất Top-k giao dịch còn hiệu lực O(n log k)
"""

from __future__ import annotations

import hashlib
import heapq
import hmac
import os
import random
import timeit
from collections import deque
from datetime import date, datetime, timedelta
from typing import Any, Callable, Optional

# ---------------------------------------------------------------------------
# Hằng số cấu hình nghiệp vụ (giả định mô phỏng, dễ thay đổi tập trung)
# ---------------------------------------------------------------------------
MAX_TRIES: int = 3
PIN_LEN: int = 4          # Có thể cấu hình 4 hoặc 6 chữ số tùy ngân hàng
DENOM: int = 50_000       # Bội số mệnh giá rút (VNĐ)
MIN_BAL: int = 50_000     # Số dư tối thiểu duy trì trong tài khoản (VNĐ)
LIM_TXN: int = 5_000_000  # Hạn mức rút mỗi lần (VNĐ)
LIM_DAY: int = 20_000_000 # Hạn mức rút mỗi ngày (VNĐ)
MINI_SIZE: int = 5        # Số giao dịch giữ trong sao kê mini
PBKDF2_ITERS: int = 100_000


def la_so_nguyen(value: Any) -> bool:
    """Kiểm tra giá trị là số nguyên thực thụ (loại trừ bool)."""
    return isinstance(value, int) and not isinstance(value, bool)


def chuan_hoa_so_the(so_the: Any) -> str:
    """Chuẩn hóa mã thẻ / số tài khoản: bỏ khoảng trắng đầu cuối và in hoa."""
    return str(so_the or "").strip().upper()


def parse_vnd_amount(raw: Any) -> tuple[Optional[int], Optional[str]]:
    """Chuyển chuỗi nhập có dấu phẩy/chấm/khoảng trắng sang số nguyên VNĐ an toàn."""
    if la_so_nguyen(raw):
        return (raw, None) if raw > 0 else (None, "Số tiền phải lớn hơn 0 đ.")
    s = str(raw or "").strip()
    if not s:
        return None, "Vui lòng nhập số tiền giao dịch."
    cleaned = s.replace(",", "").replace(".", "").replace(" ", "").replace("_", "")
    if cleaned.startswith("+"):
        cleaned = cleaned[1:]
    if cleaned.startswith("-"):
        return None, "Số tiền không được là số âm."
    if not cleaned.isdigit():
        return None, "Số tiền chỉ được chứa chữ số hợp lệ."
    val = int(cleaned)
    if val <= 0:
        return None, "Số tiền phải lớn hơn 0 đ."
    return val, None


def format_vnd(amount: Optional[int], suffix: str = " đ") -> str:
    """Định dạng số nguyên VNĐ với dấu phẩy ngăn cách hàng nghìn."""
    if amount is None:
        return f"0{suffix}"
    return f"{int(amount):,}{suffix}"


def hash_pin(pin: str, salt: bytes, iterations: int = PBKDF2_ITERS) -> bytes:
    """Băm mã PIN kèm muối ngẫu nhiên bằng PBKDF2-HMAC-SHA256."""
    return hashlib.pbkdf2_hmac("sha256", str(pin).encode("utf-8"), salt, iterations)


def kiem_tra_dinh_dang_pin(pin: str, pin_len: int = PIN_LEN) -> bool:
    """Xác nhận PIN chỉ gồm chữ số và đúng độ dài cấu hình."""
    s = str(pin or "").strip()
    return s.isdigit() and len(s) == pin_len


class ATM:
    """Lớp xử lý nghiệp vụ mô phỏng ATM tách biệt khỏi giao diện."""

    def __init__(
        self,
        max_tries: int = MAX_TRIES,
        pin_len: int = PIN_LEN,
        denom: int = DENOM,
        min_bal: int = MIN_BAL,
        lim_txn: int = LIM_TXN,
        lim_day: int = LIM_DAY,
        mini_size: int = MINI_SIZE,
        date_provider: Optional[Callable[[], date]] = None,
    ) -> None:
        self.max_tries = max_tries
        self.pin_len = pin_len
        self.denom = denom
        self.min_bal = min_bal
        self.lim_txn = lim_txn
        self.lim_day = lim_day
        self.mini_size = mini_size
        self._date_provider = date_provider
        self._day_offset = 0

        # 4 cấu trúc dữ liệu chính
        self.accounts: dict[str, dict[str, Any]] = {}
        self.history: list[dict[str, Any]] = []
        self.undo_stack: list[dict[str, Any]] = []
        self._seen_ids: set[str] = set()
        self._seq: int = 0

        # Nhật ký sự kiện vận hành phục vụ theo dõi luồng dữ liệu thời gian thực
        self.last_trace: dict[str, Any] = {
            "stage": "auth",
            "status": "Sẵn sàng",
            "message": "Chờ xác thực tài khoản và mã PIN.",
            "account": None,
            "txn_id": None,
            "time": datetime.now(),
        }
        self.security_events: deque[dict[str, Any]] = deque(maxlen=20)

    # ------------------------------------------------------------------
    # Tiện ích ngày giờ & ghi nhận trạng thái
    # ------------------------------------------------------------------
    def hom_nay(self) -> date:
        base = self._date_provider() if self._date_provider else date.today()
        return base + timedelta(days=self._day_offset)

    def tien_ngay_tiep_theo(self, days: int = 1) -> date:
        """Tiện ích mô phỏng sang ngày mới để kiểm chứng đặt lại hạn mức ngày."""
        self._day_offset += days
        new_day = self.hom_nay()
        self._ghi_su_kien("HE_THONG", f"Chuyển ngày mô phỏng sang {new_day.strftime('%d/%m/%Y')}", None)
        return new_day

    def _cap_nhat_trace(
        self,
        stage: str,
        status: str,
        message: str,
        account: Optional[str] = None,
        txn_id: Optional[str] = None,
    ) -> None:
        self.last_trace = {
            "stage": stage,
            "status": status,
            "message": message,
            "account": account,
            "txn_id": txn_id,
            "time": datetime.now(),
        }

    def _ghi_su_kien(self, loai: str, chi_tiet: str, tk: Optional[str] = None) -> None:
        self.security_events.appendleft({
            "loai": loai,
            "chi_tiet": chi_tiet,
            "tk": tk,
            "tg": datetime.now(),
        })

    # ------------------------------------------------------------------
    # Quản lý tài khoản & Xác thực (dict + PBKDF2)
    # ------------------------------------------------------------------
    def tao_tk(
        self,
        so_the: str,
        ten: str,
        pin: str,
        so_du: int,
        hang_the: str = "Signature Noir",
    ) -> None:
        key = chuan_hoa_so_the(so_the)
        if not key:
            raise ValueError("Số thẻ không được để trống.")
        if not la_so_nguyen(so_du) or so_du < 0:
            raise ValueError("Số dư khởi tạo phải là số nguyên không âm.")
        salt = os.urandom(16)
        self.accounts[key] = {
            "so_the": key,
            "ten": str(ten).strip(),
            "salt": salt,
            "pin_hash": hash_pin(pin, salt),
            "so_du": so_du,
            "sai_pin": 0,
            "khoa": False,
            "da_rut": 0,
            "ngay_rut": self.hom_nay(),
            "mini": deque(maxlen=self.mini_size),
            "hang_the": hang_the,
        }

    def dang_nhap(self, so_the: str, pin: str) -> str:
        """
        Xác thực 1 lần thử.
        Trả về: "OK" | "KHOA" | "SAI_THONG_TIN" | f"SAI_PIN (con {n} lan)"
        Lưu ý: không tiết lộ sai số thẻ hay sai mã PIN khi thẻ không tồn tại.
        """
        key = chuan_hoa_so_the(so_the)
        a = self.accounts.get(key)
        if a is None:
            self._cap_nhat_trace("auth", "Từ chối", "Thông tin đăng nhập không hợp lệ.", None)
            self._ghi_su_kien("CANH_BAO", "Từ chối đăng nhập do thông tin không khớp.", None)
            return "SAI_THONG_TIN"

        if a["khoa"]:
            self._cap_nhat_trace("auth", "Bị khóa", f"Tài khoản {key} đang bị khóa.", key)
            self._ghi_su_kien("KHOA", f"Từ chối đăng nhập tài khoản {key} đang khóa.", key)
            return "KHOA"

        if hmac.compare_digest(hash_pin(str(pin).strip(), a["salt"]), a["pin_hash"]):
            a["sai_pin"] = 0
            self._cap_nhat_trace("auth", "Hợp lệ", f"Xác thực thành công tài khoản {key}.", key)
            self._ghi_su_kien("DANG_NHAP", f"Đăng nhập thành công tài khoản {key}.", key)
            return "OK"

        a["sai_pin"] += 1
        if a["sai_pin"] >= self.max_tries:
            a["khoa"] = True
            self._cap_nhat_trace("auth", "Đã khóa", f"Tài khoản {key} bị khóa sau {self.max_tries} lần sai PIN.", key)
            self._ghi_su_kien("KHOA", f"Khóa tự động tài khoản {key} sau {self.max_tries} lần nhập sai PIN.", key)
            return "KHOA"

        con = self.max_tries - a["sai_pin"]
        self._cap_nhat_trace("auth", "Cảnh báo", f"Sai PIN tại {key}, còn {con} lần thử.", key)
        self._ghi_su_kien("SAI_PIN", f"Nhập sai PIN tại tài khoản {key} (còn {con} lần).", key)
        return f"SAI_PIN (con {con} lan)"

    def mo_khoa(self, so_the: str) -> str:
        """Quản trị viên mở khóa thẻ và đặt lại bộ đếm sai PIN."""
        key = chuan_hoa_so_the(so_the)
        a = self.accounts.get(key)
        if a is None:
            return "KHONG_TON_TAI"
        a["khoa"] = False
        a["sai_pin"] = 0
        self._cap_nhat_trace("auth", "Đã mở khóa", f"Quản trị viên đã mở khóa tài khoản {key}.", key)
        self._ghi_su_kien("MO_KHOA", f"Quản trị viên mở khóa tài khoản {key}.", key)
        return "OK"

    def xem_so_du(self, tk: str) -> int:
        key = chuan_hoa_so_the(tk)
        return self.accounts[key]["so_du"]

    def dong_bo_han_muc_ngay(self, tk: str) -> int:
        """Đặt lại da_rut nếu đã sang ngày mới và trả về số tiền đã rút trong ngày."""
        key = chuan_hoa_so_the(tk)
        a = self.accounts[key]
        today = self.hom_nay()
        if a["ngay_rut"] != today:
            a["da_rut"] = 0
            a["ngay_rut"] = today
        return a["da_rut"]

    # ------------------------------------------------------------------
    # Ghi nhận giao dịch (list append-only + deque + stack tham chiếu chung)
    # ------------------------------------------------------------------
    def _tao_ma_gd(self) -> str:
        self._seq += 1
        ma = f"GD{self._seq:04d}"
        while ma in self._seen_ids:
            self._seq += 1
            ma = f"GD{self._seq:04d}"
        self._seen_ids.add(ma)
        return ma

    def _ghi(
        self,
        tk: str,
        loai: str,
        tien: int,
        den: Optional[str] = None,
        noi_dung: str = "",
        tg: Optional[datetime] = None,
        day_to_undo: bool = True,
    ) -> dict[str, Any]:
        ts = tg or datetime.combine(self.hom_nay(), datetime.now().time())
        ma = self._tao_ma_gd()
        sender = self.accounts[tk]
        mo_ta = noi_dung.strip()
        if not mo_ta:
            if loai == "RUT":
                mo_ta = f"Rút tiền mặt từ tài khoản {tk}"
            else:
                mo_ta = f"Chuyển khoản nội bộ đến tài khoản {den}"

        gd: dict[str, Any] = {
            "ma": ma,
            "tk": tk,
            "den": den,
            "loai": loai,
            "tien": tien,
            "noi_dung": mo_ta,
            "so_du_sau": sender["so_du"],
            "so_du_nhan_sau": self.accounts[den]["so_du"] if den and den in self.accounts else None,
            "tg": ts,
            "ngay": ts.date(),
            "trang_thai": "HIEU_LUC",
        }
        # Chỉ cấp phát 1 bản ghi duy nhất, lưu cùng tham chiếu vào list, deque và stack
        self.history.append(gd)
        sender["mini"].append(gd)
        if den and den in self.accounts:
            self.accounts[den]["mini"].append(gd)
        if day_to_undo:
            self.undo_stack.append(gd)
        return gd

    # ------------------------------------------------------------------
    # Rút tiền (kiểm tra điều kiện nhiều lớp từ rẻ đến đắt)
    # ------------------------------------------------------------------
    def rut_tien(self, tk: str, tien: Any, noi_dung: str = "") -> str:
        key = chuan_hoa_so_the(tk)
        if key not in self.accounts:
            return "KHONG_TON_TAI"
        a = self.accounts[key]

        if not la_so_nguyen(tien) or tien <= 0 or tien % self.denom != 0:
            self._cap_nhat_trace("validate", "Từ chối", f"Số tiền rút không hợp lệ bội số {format_vnd(self.denom)}.", key)
            return "SAI_MENH_GIA"
        if tien > self.lim_txn:
            self._cap_nhat_trace("validate", "Từ chối", f"Vượt hạn mức rút mỗi lần ({format_vnd(self.lim_txn)}).", key)
            return "VUOT_HAN_MUC_LAN"

        da_rut = self.dong_bo_han_muc_ngay(key)
        if da_rut + tien > self.lim_day:
            self._cap_nhat_trace("validate", "Từ chối", f"Vượt hạn mức rút trong ngày ({format_vnd(self.lim_day)}).", key)
            return "VUOT_HAN_MUC_NGAY"
        if a["so_du"] - tien < self.min_bal:
            self._cap_nhat_trace("validate", "Từ chối", f"Số dư còn lại dưới mức tối thiểu ({format_vnd(self.min_bal)}).", key)
            return "KHONG_DU_SO_DU"

        a["so_du"] -= tien
        a["da_rut"] += tien
        gd = self._ghi(key, "RUT", tien, noi_dung=noi_dung or f"Rút tiền mặt tại máy ATM ({key})")
        self._cap_nhat_trace(
            "ledger",
            "Hoàn tất",
            f"Đã ghi nhận {gd['ma']}: rút {format_vnd(tien)} từ tài khoản {key}.",
            key,
            gd["ma"],
        )
        self._ghi_su_kien("RUT", f"Rút {format_vnd(tien)} từ tài khoản {key} ({gd['ma']}).", key)
        return "OK"

    # ------------------------------------------------------------------
    # Chuyển khoản nội bộ
    # ------------------------------------------------------------------
    def chuyen_khoan(
        self,
        tk_gui: str,
        tk_nhan: str,
        tien: Any,
        noi_dung: str = "",
    ) -> str:
        src = chuan_hoa_so_the(tk_gui)
        dst = chuan_hoa_so_the(tk_nhan)
        if src not in self.accounts or dst not in self.accounts or dst == src:
            self._cap_nhat_trace("validate", "Từ chối", "Tài khoản nhận không tồn tại hoặc trùng tài khoản gửi.", src)
            return "TK_NHAN_KHONG_HOP_LE"
        if not la_so_nguyen(tien) or tien <= 0:
            self._cap_nhat_trace("validate", "Từ chối", "Số tiền chuyển khoản phải là số nguyên dương.", src)
            return "SO_TIEN_KHONG_HOP_LE"

        a = self.accounts[src]
        b = self.accounts[dst]
        if a["so_du"] - tien < self.min_bal:
            self._cap_nhat_trace("validate", "Từ chối", f"Số dư còn lại dưới mức tối thiểu ({format_vnd(self.min_bal)}).", src)
            return "KHONG_DU_SO_DU"

        a["so_du"] -= tien
        b["so_du"] += tien
        mo_ta = noi_dung.strip() or f"Chuyển khoản từ {src} đến {dst}"
        gd = self._ghi(src, "CHUYEN", tien, den=dst, noi_dung=mo_ta)
        self._cap_nhat_trace(
            "ledger",
            "Hoàn tất",
            f"Đã ghi nhận {gd['ma']}: chuyển {format_vnd(tien)} từ {src} sang {dst}.",
            src,
            gd["ma"],
        )
        self._ghi_su_kien("CHUYEN", f"Chuyển {format_vnd(tien)} từ {src} sang {dst} ({gd['ma']}).", src)
        return "OK"

    # ------------------------------------------------------------------
    # Hoàn tác giao dịch gần nhất (Stack LIFO — peek trước khi pop)
    # ------------------------------------------------------------------
    def hoan_tac(self, tk: str) -> str:
        key = chuan_hoa_so_the(tk)
        if not self.undo_stack or self.undo_stack[-1]["tk"] != key:
            self._cap_nhat_trace("undo", "Không thể hoàn tác", "Không có giao dịch gần nhất thuộc tài khoản này ở đỉnh ngăn xếp.", key)
            return "KHONG_CO_GD"

        gd = self.undo_stack[-1]  # Peek trước, chưa pop
        a = self.accounts[key]
        if gd["loai"] == "RUT":
            a["so_du"] += gd["tien"]
            if a["ngay_rut"] == gd["ngay"]:
                a["da_rut"] = max(0, a["da_rut"] - gd["tien"])
        else:
            b = self.accounts[gd["den"]]
            if b["so_du"] < gd["tien"]:
                self._cap_nhat_trace(
                    "undo",
                    "Từ chối hoàn tác",
                    f"Tài khoản nhận {gd['den']} không đủ số dư để hoàn lại {format_vnd(gd['tien'])}.",
                    key,
                    gd["ma"],
                )
                return "TK_NHAN_DA_TIEU"
            b["so_du"] -= gd["tien"]
            a["so_du"] += gd["tien"]

        # Chỉ pop và gắn cờ sau khi mọi kiểm tra đã hợp lệ
        self.undo_stack.pop()
        gd["trang_thai"] = "DA_HOAN_TAC"
        self._cap_nhat_trace(
            "undo",
            "Đã hoàn tác",
            f"Đã hoàn tác {gd['ma']} ({format_vnd(gd['tien'])}), khôi phục số dư tài khoản {key}.",
            key,
            gd["ma"],
        )
        self._ghi_su_kien("HOAN_TAC", f"Hoàn tác {gd['ma']} cho tài khoản {key}.", key)
        return "OK"

    # ------------------------------------------------------------------
    # Truy vấn lịch sử & sao kê mini
    # ------------------------------------------------------------------
    def sao_ke_mini(self, tk: str) -> list[dict[str, Any]]:
        """Trả tối đa 5 giao dịch gần nhất của tài khoản (mới nhất đứng đầu)."""
        key = chuan_hoa_so_the(tk)
        return list(reversed(self.accounts[key]["mini"]))

    def lich_su_cua_tk(self, tk: str) -> list[dict[str, Any]]:
        """Lọc toàn bộ giao dịch liên quan đến tài khoản (gửi, rút, hoặc nhận)."""
        key = chuan_hoa_so_the(tk)
        return [gd for gd in self.history if gd["tk"] == key or gd["den"] == key]


# ---------------------------------------------------------------------------
# Giải thuật hỗ trợ: Sắp xếp, Top-k Heap, Tìm tuần tự & Tìm nhị phân
# ---------------------------------------------------------------------------
def sap_xep(
    history: list[dict[str, Any]],
    key_name: str = "tien",
    reverse: bool = False,
) -> list[dict[str, Any]]:
    """Tạo bản sao đã sắp xếp mà không làm xáo trộn thứ tự thời gian gốc của sổ cái."""
    return sorted(history, key=lambda gd: gd[key_name], reverse=reverse)


def top_k(
    history: list[dict[str, Any]],
    k: int,
    chi_hieu_luc: bool = True,
) -> list[dict[str, Any]]:
    """Lọc k giao dịch lớn nhất bằng Min-Heap (O(n log k), bộ nhớ O(k))."""
    if not history or not la_so_nguyen(k) or k <= 0:
        return []
    pool = (
        [gd for gd in history if gd.get("trang_thai", "HIEU_LUC") == "HIEU_LUC"]
        if chi_hieu_luc
        else list(history)
    )
    if not pool:
        return []
    return heapq.nlargest(k, pool, key=lambda gd: gd["tien"])


def tim_tuan_tu(
    ds: list[Any],
    muc_tieu: int,
    key_fn: Optional[Callable[[Any], int]] = None,
) -> Optional[int]:
    """Tìm tuần tự O(n); trả về chỉ số đầu tiên tìm thấy hoặc None."""
    fn = key_fn or (lambda x: x["tien"] if isinstance(x, dict) else x)
    for i, item in enumerate(ds):
        if fn(item) == muc_tieu:
            return i
    return None


def tim_tuan_tu_co_buoc(
    ds: list[Any],
    muc_tieu: int,
    key_fn: Optional[Callable[[Any], int]] = None,
) -> tuple[Optional[int], int]:
    fn = key_fn or (lambda x: x["tien"] if isinstance(x, dict) else x)
    steps = 0
    for i, item in enumerate(ds):
        steps += 1
        if fn(item) == muc_tieu:
            return i, steps
    return None, steps


def tim_nhi_phan(
    ds_da_sap: list[Any],
    muc_tieu: int,
    key_fn: Optional[Callable[[Any], int]] = None,
) -> Optional[int]:
    """Tìm nhị phân O(log n) trên danh sách đã sắp tăng dần."""
    fn = key_fn or (lambda x: x["tien"] if isinstance(x, dict) else x)
    lo, hi = 0, len(ds_da_sap) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        val = fn(ds_da_sap[mid])
        if val == muc_tieu:
            return mid
        if val < muc_tieu:
            lo = mid + 1
        else:
            hi = mid - 1
    return None


def tim_nhi_phan_co_buoc(
    ds_da_sap: list[Any],
    muc_tieu: int,
    key_fn: Optional[Callable[[Any], int]] = None,
) -> tuple[Optional[int], int]:
    fn = key_fn or (lambda x: x["tien"] if isinstance(x, dict) else x)
    lo, hi = 0, len(ds_da_sap) - 1
    steps = 0
    while lo <= hi:
        steps += 1
        mid = (lo + hi) // 2
        val = fn(ds_da_sap[mid])
        if val == muc_tieu:
            return mid, steps
        if val < muc_tieu:
            lo = mid + 1
        else:
            hi = mid - 1
    return None, steps


# ---------------------------------------------------------------------------
# Dữ liệu mẫu & Thực nghiệm hiệu năng (timeit đo thực tế)
# ---------------------------------------------------------------------------
DEMO_ACCOUNTS: list[tuple[str, str, str, int, str]] = [
    ("TK001", "Thai Van Duy",        "1234", 12_500_000, "Signature Noir"),
    ("TK002", "Tran Van Chi",        "2345",  8_000_000, "Gold Priority"),
    ("TK003", "Nguyen Tran Gia Han", "3456", 15_000_000, "Signature Noir"),
    ("TK004", "Le Duc Tai",          "4567", 20_000_000, "Signature Noir"),
    ("TK005", "Pham Thu Ha",         "5678",  6_500_000, "Jade Classic"),
    ("TK006", "Vo Duc Minh",         "6789", 25_000_000, "Signature Noir"),
    ("TK007", "Dang Ngoc Linh",      "7890", 10_000_000, "Gold Priority"),
    ("TK008", "Bui Quang Huy",       "8901",  4_000_000, "Jade Classic"),
    ("TK009", "Do Thi Mai",          "9012", 18_000_000, "Signature Noir"),
    ("TK010", "Huynh Thanh Phong",   "1122",  2_000_000, "Jade Classic"),
]


def tao_atm_mau(seed_history: bool = True) -> ATM:
    """Khởi tạo đối tượng ATM với 10 tài khoản mẫu (và giao dịch mẫu tùy chọn)."""
    atm = ATM()
    for so_the, ten, pin, so_du, hang in DEMO_ACCOUNTS:
        atm.tao_tk(so_the, ten, pin, so_du, hang_the=hang)

    if seed_history:
        today = atm.hom_nay()
        prev_day = today - timedelta(days=1)
        seeded = [
            ("TK001", "RUT",    None,    500_000, "Rút tiền mặt chi tiêu sinh hoạt", datetime.combine(prev_day, datetime.strptime("08:42", "%H:%M").time())),
            ("TK003", "CHUYEN", "TK001", 2_000_000, "Thanh toán học phí kỳ học", datetime.combine(prev_day, datetime.strptime("14:18", "%H:%M").time())),
            ("TK001", "CHUYEN", "TK002", 1_200_000, "Chuyển tiền chia sẻ chi phí nhóm", datetime.combine(prev_day, datetime.strptime("19:05", "%H:%M").time())),
            ("TK005", "RUT",    None,    1_500_000, "Rút tiền mặt cuối tuần", datetime.combine(today, datetime.strptime("07:55", "%H:%M").time())),
            ("TK002", "CHUYEN", "TK001",   800_000, "Hoàn trả chi phí mua tài liệu", datetime.combine(today, datetime.strptime("09:12", "%H:%M").time())),
            ("TK001", "RUT",    None,    1_000_000, "Rút tiền mặt giao dịch sáng nay", datetime.combine(today, datetime.strptime("09:40", "%H:%M").time())),
            ("TK007", "CHUYEN", "TK009", 4_500_000, "Chuyển khoản nội bộ đặt cọc", datetime.combine(today, datetime.strptime("10:05", "%H:%M").time())),
            ("TK001", "CHUYEN", "TK004",   600_000, "Chuyển tiền hỗ trợ sách giáo khoa", datetime.combine(today, datetime.strptime("10:28", "%H:%M").time())),
        ]
        # Tạo dữ liệu lịch sử nhất quán để biểu đồ, Top-k và sao kê mini hiển thị sinh động ngay lần đầu
        for tk, loai, den, tien, mo_ta, tg in seeded:
            a = atm.accounts[tk]
            if loai == "RUT":
                a["so_du"] -= tien
                if tg.date() == today:
                    a["da_rut"] += tien
            else:
                a["so_du"] -= tien
                atm.accounts[den]["so_du"] += tien
            atm._ghi(tk, loai, tien, den=den, noi_dung=mo_ta, tg=tg, day_to_undo=True)

        atm._cap_nhat_trace("auth", "Sẵn sàng", "Hệ thống ZenATM đã nạp 10 tài khoản mẫu và 8 giao dịch ban đầu.", None)
    return atm


def sinh_giao_dich_gia(n: int, seed: int = 42) -> list[dict[str, Any]]:
    """Sinh n bản ghi giao dịch giả phục vụ thực nghiệm hiệu năng tái lập được."""
    rng = random.Random(seed)
    tks = [item[0] for item in DEMO_ACCOUNTS]
    return [
        {
            "ma": f"SIM{i + 1:06d}",
            "tk": rng.choice(tks),
            "tien": rng.randint(1, 100) * DENOM,
            "trang_thai": "HIEU_LUC",
        }
        for i in range(n)
    ]


def chay_benchmark(
    sizes: tuple[int, ...] = (100, 1_000, 10_000),
    repeats: int = 10,
    seed: int = 42,
    k: int = 5,
) -> list[dict[str, float]]:
    """
    Đo thời gian thực tế bằng timeit.default_timer cho 4 cặp so sánh:
    1. Tìm tuần tự vs Tìm nhị phân (kèm chi phí sắp xếp riêng)
    2. list.pop(0) vs deque.popleft()
    3. sorted()[:k] vs heapq.nlargest(k)
    4. Duyệt list tài khoản vs Tra cứu dict tài khoản
    """
    results: list[dict[str, float]] = []
    rng = random.Random(seed)

    for n in sizes:
        data = sinh_giao_dich_gia(n, seed=seed)
        sorted_data = sorted(data, key=lambda g: g["tien"])
        target = rng.choice(data)["tien"]

        # 1. Tìm tuần tự vs nhị phân + chi phí sắp xếp
        t0 = timeit.default_timer()
        for _ in range(repeats):
            sorted(data, key=lambda g: g["tien"])
        t_sort = (timeit.default_timer() - t0) / repeats

        t0 = timeit.default_timer()
        for _ in range(repeats):
            tim_tuan_tu(data, target)
        t_linear = (timeit.default_timer() - t0) / repeats

        t0 = timeit.default_timer()
        for _ in range(repeats):
            tim_nhi_phan(sorted_data, target)
        t_binary = (timeit.default_timer() - t0) / repeats

        # 2. list.pop(0) vs deque.popleft() (lặp min(n, 300) lần để tránh quá chậm khi n lớn)
        pops = min(n, 500)
        t0 = timeit.default_timer()
        for _ in range(repeats):
            tmp_l = list(range(n))
            for _ in range(pops):
                tmp_l.pop(0)
        t_list_pop = (timeit.default_timer() - t0) / repeats

        t0 = timeit.default_timer()
        for _ in range(repeats):
            tmp_d = deque(range(n))
            for _ in range(pops):
                tmp_d.popleft()
        t_deque_pop = (timeit.default_timer() - t0) / repeats

        # 3. sorted()[:k] vs heapq.nlargest(k)
        t0 = timeit.default_timer()
        for _ in range(repeats):
            sorted(data, key=lambda g: g["tien"], reverse=True)[:k]
        t_sorted_topk = (timeit.default_timer() - t0) / repeats

        t0 = timeit.default_timer()
        for _ in range(repeats):
            heapq.nlargest(k, data, key=lambda g: g["tien"])
        t_heap_topk = (timeit.default_timer() - t0) / repeats

        # 4. Duyệt list tài khoản vs tra cứu dict
        keys = [f"TK{i:06d}" for i in range(n)]
        acc_list = [{"so_the": ky, "so_du": i * 1000} for i, ky in enumerate(keys)]
        acc_dict = {ky: {"so_the": ky, "so_du": i * 1000} for i, ky in enumerate(keys)}
        lookup_key = keys[int(n * 0.8)]

        t0 = timeit.default_timer()
        for _ in range(repeats):
            next((x for x in acc_list if x["so_the"] == lookup_key), None)
        t_list_lookup = (timeit.default_timer() - t0) / repeats

        t0 = timeit.default_timer()
        for _ in range(repeats):
            acc_dict.get(lookup_key)
        t_dict_lookup = (timeit.default_timer() - t0) / repeats

        results.append({
            "n": float(n),
            "sort_ms": t_sort * 1000,
            "linear_ms": t_linear * 1000,
            "binary_ms": t_binary * 1000,
            "list_pop_ms": t_list_pop * 1000,
            "deque_pop_ms": t_deque_pop * 1000,
            "sorted_topk_ms": t_sorted_topk * 1000,
            "heap_topk_ms": t_heap_topk * 1000,
            "list_lookup_ms": t_list_lookup * 1000,
            "dict_lookup_ms": t_dict_lookup * 1000,
        })

    return results
