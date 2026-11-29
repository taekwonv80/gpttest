import asyncio
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, patch


MODULE_PATH = Path(__file__).parents[1] / "scripts" / "naver_place_rank_collector.py"
SPEC = importlib.util.spec_from_file_location("naver_place_rank_collector", MODULE_PATH)
collector = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(collector)


class NaverPlaceRankCollectorTests(unittest.TestCase):
    def test_find_rank_keeps_first_visible_matching_result(self):
        cards = [
            "다른 식당\n한식",
            "택이네조개전골 장현지구점x바다를품다 시흥플랑드르근처\n조개요리",
            "택이네조개전골 장현지구점x바다를품다 시흥플랑드르근처\n광고",
        ]
        result = collector.find_rank(cards, ["택이네조개전골 장현지구점"])
        self.assertEqual(result["rank"], 2)
        self.assertFalse(result["is_ad"])

    def test_find_rank_can_use_results_below_first_viewport(self):
        cards = [f"다른 식당 {index}" for index in range(12)]
        cards.append("택이네조개전골 장현지구점x바다를품다 시흥플랑드르근처\n조개요리")
        result = collector.find_rank(cards, ["택이네조개전골 장현지구점"])
        self.assertEqual(result["rank"], 13)

    def test_rank_status_marks_unmatched_top_100_as_outside(self):
        self.assertEqual(collector.rank_status(None, 100), "outside_top_100")
        self.assertEqual(collector.rank_status(None, 92), "outside_top_100")

    def test_history_appends_measurement(self):
        history = {"schema_version": 1, "measurements": []}
        measurement = {
            "keyword": "장현동맛집",
            "measured_at": "2026-10-05T09:15:00+09:00",
            "rank": 8,
        }
        saved = collector.append_history(history, [measurement], "1827896507")
        self.assertEqual(saved["place_id"], "1827896507")
        self.assertEqual(saved["measurements"][0]["rank"], 8)

    def test_measurement_failure_skips_keyword_and_keeps_later_results(self):
        config = {
            "place": {"name": "택이네", "aliases": []},
            "keywords": ["첫키워드", "실패키워드", "마지막키워드"],
        }

        async def result_cards(keyword):
            if keyword == "실패키워드":
                raise collector.RankCollectionError("검색 결과를 읽지 못했습니다")
            return ["택이네\n한식"]

        with (
            patch.object(collector, "collect_keyword_volumes", return_value={key: collector.pending_volume() for key in config["keywords"]}),
            patch.object(collector, "collect_keyword_trends", new=AsyncMock(return_value={key: [] for key in config["keywords"]})),
            patch.object(collector, "public_result_cards", side_effect=result_cards),
        ):
            results = asyncio.run(collector.collect_measurements(config))

        self.assertEqual([item["keyword"] for item in results], ["첫키워드", "마지막키워드"])

    def test_history_updated_at_uses_latest_measurement(self):
        results = collector.append_history(
            {"schema_version": 1, "measurements": []},
            [
                {"keyword": "첫키워드", "measured_at": "2026-11-28T09:00:00+09:00"},
                {"keyword": "마지막키워드", "measured_at": "2026-11-28T09:05:00+09:00"},
            ],
            "1827896507",
        )
        self.assertEqual(results["updated_at"], "2026-11-28T09:05:00+09:00")

    def test_search_volume_uses_exact_keyword_row(self):
        result = collector.search_volume(
            [
                {"relKeyword": "장현동맛집 추천", "monthlyPcQcCnt": 900, "monthlyMobileQcCnt": 1200},
                {"relKeyword": "장현동맛집", "monthlyPcQcCnt": "130", "monthlyMobileQcCnt": "1220"},
            ],
            "장현동맛집",
        )
        self.assertEqual(result["monthly_pc_searches"], 130)
        self.assertEqual(result["monthly_mobile_searches"], 1220)
        self.assertEqual(result["monthly_searches"], 1350)


if __name__ == "__main__":
    unittest.main()
