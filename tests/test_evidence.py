from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/ott-movies/scripts"))
from catalog import movie
from movies import check_availability_batch as batch, find_movies


def candidate(plot):
    return movie("달", "Moon", 2020, 90, ["SF"], plot, 8, {"tvk": "https://tving.com/m"}, "source")


class Evidence(unittest.TestCase):
    def test_late_evidence_keeps_review_and_does_not_change_original(self):
        clue = "잠에서 깨도 꿈과 현실을 구분하지 못한다."
        plot = "배우가 되는 꿈을 꾼다. " + "긴 이야기. " * 25 + clue
        film = candidate(plot)
        with patch("movies.justwatch", return_value=[film]):
            out = batch(["달"], ["티빙"], brief=True, recommendation=True, clues=["꿈", "현실"])
            self.assertEqual(out["movies"][0][3], clue + "…")
            self.assertEqual(out["review"]["truncated_overview"], ["달 (2020)"])
            for terms in (None, ["미스터리"]):
                row = find_movies(["티빙"], clues=terms)["movies"][0]
                self.assertEqual(row["overview"], plot[:160])
                self.assertNotIn("_synopsis", row)

    def test_negation_and_exact_boundary(self):
        sentence = "꿈과 현실을 구분할 수\n없다."
        plot = "가" * (4096 - len(sentence) - 2) + ". " + sentence
        for text, expected in [(plot, sentence), (plot + "추가", plot[:160])]:
            with patch("movies.justwatch", return_value=[candidate(text)]):
                result = find_movies(["티빙"], clues=["꿈", "현실"])
                self.assertEqual(result["movies"][0]["overview"], expected)

    def test_short_plot_and_unmatched_filters(self):
        with patch("movies.justwatch", return_value=[candidate("이는 꿈이 아니다.")]):
            row = find_movies(["티빙"], clues=["꿈"])["movies"][0]
            self.assertEqual(row["overview"], "이는 꿈이 아니다.")
            self.assertFalse(row["overview_truncated"])
            self.assertFalse(find_movies(["티빙"], clues=["꿈"], max_minutes=80)["movies"])

    def test_invalid_clues(self):
        for terms in ([], ["꿈"] * 6, ["  "], ["?!"], ["가" * 41]):
            self.assertEqual(find_movies(["티빙"], clues=terms)["status"], "invalid_filter")
        self.assertEqual(find_movies(["티빙"], compact=True, clues=["꿈"])["status"], "invalid_filter")
        self.assertEqual(batch(["달"], ["티빙"], clues=["꿈"])["status"], "invalid_filter")
