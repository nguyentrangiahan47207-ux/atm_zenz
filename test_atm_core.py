"""
test_atm_core.py — Bộ kiểm thử tự động TC01–TC22 cho ZenATM v4-final

Chạy bằng lệnh:
    python test_atm_core.py
"""

from datetime import date, timedelta
import unittest

from atm_core import (
    ATM,
    DENOM,
    LIM_DAY,
    LIM_TXN,
    DEMO_ACCOUNTS,
    MIN_BAL,
    sap_xep,
    tao_atm_mau,
    tim_nhi_phan,
    tim_tuan_tu,
    top_k,
)


class FakeClock:
    def __init__(self, start: date) -> None:
        self.current = start

    def today(self) -> date:
        return self.current

    def advance(self, days: int = 1) -> None:
        self.current += timedelta(days=days)


class TestZenATM(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock(date(2026, 12, 25))
        self.atm = ATM(date_provider=self.clock.today)
        self.atm.tao_tk("TK001", "Thai Van Duy", "1234", 30_000_000)
        self.atm.tao_tk("TK002", "Tran Van Chi", "2345", 5_000_000)
        self.atm.tao_tk("TK003", "Nguyen Tran Gia Han", "3456", 120_000)

    def test_tc01_login_success(self) -> None:
        self.assertEqual(self.atm.dang_nhap("tk001 ", "1234"), "OK")

    def test_tc02_wrong_pin_once(self) -> None:
        kq = self.atm.dang_nhap("TK001", "0000")
        self.assertIn("SAI_PIN", kq)
        self.assertIn("2", kq)

    def test_tc03_lock_after_three_wrong_pins(self) -> None:
        self.atm.dang_nhap("TK001", "0000")
        self.atm.dang_nhap("TK001", "1111")
        kq = self.atm.dang_nhap("TK001", "2222")
        self.assertEqual(kq, "KHOA")
        self.assertTrue(self.atm.accounts["TK001"]["khoa"])

    def test_tc04_correct_pin_after_lock_stays_locked(self) -> None:
        for _ in range(3):
            self.atm.dang_nhap("TK001", "0000")
        self.assertEqual(self.atm.dang_nhap("TK001", "1234"), "KHOA")

    def test_tc05_two_wrong_then_right_resets_counter(self) -> None:
        self.atm.dang_nhap("TK001", "0000")
        self.atm.dang_nhap("TK001", "1111")
        self.assertEqual(self.atm.dang_nhap("TK001", "1234"), "OK")
        self.assertEqual(self.atm.accounts["TK001"]["sai_pin"], 0)

    def test_tc06_nonexistent_card_generic_error(self) -> None:
        self.assertEqual(self.atm.dang_nhap("TK999", "1234"), "SAI_THONG_TIN")

    def test_tc07_admin_unlock_then_login(self) -> None:
        for _ in range(3):
            self.atm.dang_nhap("TK001", "0000")
        self.assertEqual(self.atm.mo_khoa("TK001"), "OK")
        self.assertEqual(self.atm.dang_nhap("TK001", "1234"), "OK")
        self.assertEqual(self.atm.mo_khoa("TK999"), "KHONG_TON_TAI")

    def test_tc08_withdraw_invalid_denomination(self) -> None:
        self.assertEqual(self.atm.rut_tien("TK001", 120_000), "SAI_MENH_GIA")
        self.assertEqual(DENOM, 50_000)

    def test_tc09_withdraw_exceeds_per_transaction_limit(self) -> None:
        self.assertEqual(self.atm.rut_tien("TK001", LIM_TXN + 50_000), "VUOT_HAN_MUC_LAN")

    def test_tc10_withdraw_exceeds_daily_limit(self) -> None:
        for _ in range(4):
            self.assertEqual(self.atm.rut_tien("TK001", 5_000_000), "OK")
        self.assertEqual(self.atm.accounts["TK001"]["da_rut"], LIM_DAY)
        self.assertEqual(self.atm.rut_tien("TK001", 50_000), "VUOT_HAN_MUC_NGAY")

    def test_tc11_daily_limit_resets_next_day(self) -> None:
        for _ in range(4):
            self.assertEqual(self.atm.rut_tien("TK001", 5_000_000), "OK")
        self.clock.advance(1)
        self.assertEqual(self.atm.rut_tien("TK001", 500_000), "OK")

    def test_tc12_withdraw_below_min_balance(self) -> None:
        # TK003 has 120,000; MIN_BAL is 50,000 => withdrawing 100,000 leaves 20,000 < 50,000
        self.assertEqual(self.atm.rut_tien("TK003", 100_000), "KHONG_DU_SO_DU")
        self.assertEqual(MIN_BAL, 50_000)

    def test_tc13_withdraw_negative_zero_non_int(self) -> None:
        for bad in (-50_000, 0, "abc", 100_000.5, True, None):
            self.assertEqual(self.atm.rut_tien("TK001", bad), "SAI_MENH_GIA")

    def test_tc14_transfer_valid_conserves_total_balance(self) -> None:
        total_before = self.atm.xem_so_du("TK001") + self.atm.xem_so_du("TK002")
        self.assertEqual(self.atm.chuyen_khoan("TK001", "TK002", 1_500_000), "OK")
        total_after = self.atm.xem_so_du("TK001") + self.atm.xem_so_du("TK002")
        self.assertEqual(total_before, total_after)
        self.assertEqual(self.atm.xem_so_du("TK001"), 28_500_000)
        self.assertEqual(self.atm.xem_so_du("TK002"), 6_500_000)

    def test_tc15_transfer_self_or_nonexistent(self) -> None:
        self.assertEqual(self.atm.chuyen_khoan("TK001", "TK001", 100_000), "TK_NHAN_KHONG_HOP_LE")
        self.assertEqual(self.atm.chuyen_khoan("TK001", "TK999", 100_000), "TK_NHAN_KHONG_HOP_LE")

    def test_tc16_undo_empty_stack(self) -> None:
        self.assertEqual(self.atm.hoan_tac("TK001"), "KHONG_CO_GD")

    def test_tc17_undo_after_withdraw_restores_balance_and_flag(self) -> None:
        before = self.atm.xem_so_du("TK001")
        self.assertEqual(self.atm.rut_tien("TK001", 1_000_000), "OK")
        self.assertEqual(self.atm.hoan_tac("TK001"), "OK")
        self.assertEqual(self.atm.xem_so_du("TK001"), before)
        self.assertEqual(self.atm.accounts["TK001"]["da_rut"], 0)
        self.assertEqual(self.atm.history[-1]["trang_thai"], "DA_HOAN_TAC")

    def test_tc18_cannot_undo_another_account_transaction(self) -> None:
        self.assertEqual(self.atm.rut_tien("TK001", 500_000), "OK")
        self.assertEqual(self.atm.hoan_tac("TK002"), "KHONG_CO_GD")
        self.assertEqual(len(self.atm.undo_stack), 1)

    def test_tc19_undo_transfer_when_receiver_spent_keeps_stack(self) -> None:
        self.assertEqual(self.atm.chuyen_khoan("TK001", "TK002", 2_000_000), "OK")
        # TK002 drains balance below 2,000,000
        self.assertEqual(self.atm.chuyen_khoan("TK002", "TK003", 6_500_000), "OK")
        # Move TK002's txn off only to verify TK001 transfer undo directly via dedicated ATM
        atm2 = ATM(date_provider=self.clock.today)
        atm2.tao_tk("TK001", "A", "1234", 5_000_000)
        atm2.tao_tk("TK002", "B", "5678", 500_000)
        atm2.chuyen_khoan("TK001", "TK002", 2_000_000)
        atm2.accounts["TK002"]["so_du"] = 100_000  # giả lập TK nhận đã tiêu hết tiền
        stack_len = len(atm2.undo_stack)
        self.assertEqual(atm2.hoan_tac("TK001"), "TK_NHAN_DA_TIEU")
        self.assertEqual(len(atm2.undo_stack), stack_len)
        self.assertEqual(atm2.history[-1]["trang_thai"], "HIEU_LUC")

    def test_tc20_mini_statement_keeps_latest_five(self) -> None:
        for i in range(7):
            self.assertEqual(self.atm.rut_tien("TK001", (i + 1) * 50_000), "OK")
        mini = self.atm.sao_ke_mini("TK001")
        self.assertEqual(len(mini), 5)
        self.assertEqual([g["tien"] for g in mini], [350_000, 300_000, 250_000, 200_000, 150_000])

    def test_tc21_top_k_edge_cases(self) -> None:
        self.assertEqual(top_k([], 3), [])
        self.atm.rut_tien("TK001", 500_000)
        self.atm.rut_tien("TK001", 1_500_000)
        self.assertEqual(top_k(self.atm.history, 0), [])
        res_big = top_k(self.atm.history, 10)
        self.assertEqual(len(res_big), 2)
        self.assertEqual([g["tien"] for g in res_big], [1_500_000, 500_000])

    def test_tc22_sort_and_search_edge_cases(self) -> None:
        # Danh sách rỗng
        self.assertIsNone(tim_tuan_tu([], 100))
        self.assertIsNone(tim_nhi_phan([], 100))
        # Một phần tử
        single = [{"ma": "G1", "tien": 500_000}]
        self.assertEqual(tim_nhi_phan(single, 500_000), 0)
        self.assertIsNone(tim_nhi_phan(single, 200_000))
        # Trùng, tăng dần, giảm dần, không tồn tại
        raw = [
            {"ma": "G1", "tien": 1_000_000},
            {"ma": "G2", "tien": 500_000},
            {"ma": "G3", "tien": 500_000},
            {"ma": "G4", "tien": 2_000_000},
        ]
        asc = sap_xep(raw, "tien", reverse=False)
        desc = sap_xep(raw, "tien", reverse=True)
        self.assertEqual([g["tien"] for g in asc], [500_000, 500_000, 1_000_000, 2_000_000])
        self.assertEqual([g["tien"] for g in desc], [2_000_000, 1_000_000, 500_000, 500_000])
        idx_bin = tim_nhi_phan(asc, 500_000)
        self.assertIsNotNone(idx_bin)
        self.assertEqual(asc[idx_bin]["tien"], 500_000)
        self.assertIsNone(tim_nhi_phan(asc, 999_000))
        self.assertEqual(tim_tuan_tu(raw, 2_000_000), 3)


class TestDemoAccounts(unittest.TestCase):
    def test_ten_demo_accounts_match_v3(self) -> None:
        expected = [
            ("TK001", "Thai Van Duy",        "1234", 12_500_000),
            ("TK002", "Tran Van Chi",        "2345",  8_000_000),
            ("TK003", "Nguyen Tran Gia Han", "3456", 15_000_000),
            ("TK004", "Le Duc Tai",          "4567", 20_000_000),
            ("TK005", "Pham Thu Ha",         "5678",  6_500_000),
            ("TK006", "Vo Duc Minh",         "6789", 25_000_000),
            ("TK007", "Dang Ngoc Linh",      "7890", 10_000_000),
            ("TK008", "Bui Quang Huy",       "8901",  4_000_000),
            ("TK009", "Do Thi Mai",          "9012", 18_000_000),
            ("TK010", "Huynh Thanh Phong",   "1122",  2_000_000),
        ]
        self.assertEqual(len(DEMO_ACCOUNTS), 10)
        actual = [(so_the, ten, pin, so_du) for so_the, ten, pin, so_du, _hang in DEMO_ACCOUNTS]
        self.assertEqual(actual, expected)

    def test_seeded_and_unseeded_atm_balances_valid(self) -> None:
        atm_clean = tao_atm_mau(seed_history=False)
        for so_the, ten, pin, so_du, _hang in DEMO_ACCOUNTS:
            self.assertEqual(atm_clean.accounts[so_the]["ten"], ten)
            self.assertEqual(atm_clean.xem_so_du(so_the), so_du)
            self.assertEqual(atm_clean.dang_nhap(so_the, pin), "OK")

        atm_seeded = tao_atm_mau(seed_history=True)
        for so_the, _ten, _pin, _so_du, _hang in DEMO_ACCOUNTS:
            self.assertGreaterEqual(atm_seeded.xem_so_du(so_the), MIN_BAL)


if __name__ == "__main__":
    unittest.main(verbosity=2)
