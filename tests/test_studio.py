"""python -m unittest discover tests   (no network, no accounts)"""
import copy, datetime as dt, json, unittest
from unittest import mock
from studio import ledger, publisher, story, trends
from studio.__main__ import target_date
from studio.publish import buffer, youtube
from studio.publish.errors import Rejected, Unknown
from studio.config import ROOT

SAMPLE = json.loads((ROOT / "samples" / "sample_story.json").read_text())
CFG = {"mode": "live", "made_for_kids": True, "label_ai_generated": True, "platforms": ["tiktok"]}

def ledger_with(status="pending", attempts=0):
    return {"videos": {"2026-01-01-1": {"created": "a", "due": "2026-01-01T17:00:00Z", "sha256": "x", "video_url": "https://e/x.mp4",
                                        "story": SAMPLE, "platforms": {"tiktok": {"status": status, "attempts": attempts}}}}}

@mock.patch.object(ledger, "save", lambda *a, **k: None)
@mock.patch.object(buffer, "channels", lambda: {"tiktok": "ch1"})
@mock.patch("studio.notify.send", lambda *a: None)
class Publishing(unittest.TestCase):
    def run_publish(self, data, **create):
        with mock.patch.object(buffer, "create", **create) as m:
            publisher.publish_all(CFG, data, None)
        return data["videos"]["2026-01-01-1"]["platforms"]["tiktok"], m

    def test_success_then_rerun_never_posts_twice(self):
        data = ledger_with()
        st, m = self.run_publish(data, return_value="p1")
        self.assertEqual((st["status"], m.call_count), ("scheduled", 1))
        _, m2 = self.run_publish(data, return_value="p2")
        self.assertEqual(m2.call_count, 0)

    def test_rejection_retries_max_three_times(self):
        data = ledger_with()
        calls = sum(self.run_publish(data, side_effect=Rejected("no"))[1].call_count for _ in range(6))
        self.assertEqual(calls, 3)

    def test_unknown_outcome_is_never_retried(self):
        data = ledger_with()
        st, _ = self.run_publish(data, side_effect=Unknown("timeout"))
        self.assertEqual(st["status"], "unknown")
        self.assertEqual(self.run_publish(data, return_value="p")[1].call_count, 0)

    def test_crashed_mid_upload_is_not_resent(self):
        self.assertEqual(self.run_publish(ledger_with("submitting", 1), return_value="p")[1].call_count, 0)

    def test_same_video_under_new_id_is_blocked(self):
        data = ledger_with("published", 1)
        twin = copy.deepcopy(data["videos"]["2026-01-01-1"])
        twin.update(created="b", platforms={"tiktok": {"status": "pending", "attempts": 0}})
        data["videos"]["2026-01-02-1"] = twin
        self.assertEqual(self.run_publish(data, return_value="p")[1].call_count, 0)

    def test_kids_declaration_required(self):
        with self.assertRaises(SystemExit):
            publisher.publish_all({**CFG, "made_for_kids": None}, ledger_with(), None)

class Scheduling(unittest.TestCase):
    def test_main_and_backup_runs_target_the_same_upcoming_day(self):
        cfg = {"audience_timezone": "America/New_York", "slots": ["12:00", "18:00"]}
        for hour, minute in ((3, 17), (6, 47)):
            now = dt.datetime(2026, 12, 29, hour, minute, tzinfo=dt.timezone.utc)
            self.assertEqual(target_date(cfg, now), dt.date(2026, 12, 29))

class Trends(unittest.TestCase):
    CFG = {"story": {"categories": ["family drama", "rich versus poor", "school story", "superhero"]}}

    def test_popular_titles_become_two_of_our_themes(self):
        seen = [("Poor girl vs RICH girl", 3_000_000), ("The school bully", 2_000_000)]
        got = trends.pick(self.CFG, dt.date(2026, 1, 1), seen)
        self.assertEqual(sorted(got), ["rich versus poor", "school story"])

    def test_no_trend_data_still_gives_two_different_themes(self):
        got = trends.pick(self.CFG, dt.date(2026, 1, 1), [])
        self.assertEqual(len(set(got)), 2)

class Content(unittest.TestCase):
    def test_sample_valid_and_bad_stories_rejected(self):
        story.validate(copy.deepcopy(SAMPLE))
        for change in (lambda s: s["scenes"][0]["lines"][0].update(text="He had a gun"),
                       lambda s: s["scenes"][0].update(setting="moon"),
                       lambda s: s.update(scenes=s["scenes"][:1])):
            bad = copy.deepcopy(SAMPLE); change(bad)
            with self.assertRaises(story.StoryError):
                story.validate(bad)

    def test_originality(self):
        self.assertTrue(story.too_similar(SAMPLE, [SAMPLE]))
        self.assertFalse(story.too_similar(SAMPLE, [{"title": "Robot Dog", "logline": "A puppy builds a spaceship."}]))

    def test_payloads(self):
        p = buffer.post_input("instagram", "c", SAMPLE, "u", "2026-01-01T00:00:00Z", "test", True)
        self.assertTrue(p["saveToDraft"])
        self.assertEqual(p["metadata"]["instagram"]["type"], "reel")
        self.assertNotIn("publishAt", youtube.metadata(SAMPLE, "z", "test", True)["status"])
        self.assertIn("publishAt", youtube.metadata(SAMPLE, "z", "live", True)["status"])

    def test_youtube_through_buffer(self):
        p = buffer.post_input("youtube", "c", SAMPLE, "u", "2026-01-01T00:00:00Z", "test", True, False)
        self.assertTrue(p["saveToDraft"])
        self.assertEqual(p["metadata"]["youtube"]["categoryId"], "1")
        self.assertFalse(p["metadata"]["youtube"]["madeForKids"])

    def test_late_slot_moves_forward(self):
        now = dt.datetime(2026, 1, 1, 18, tzinfo=dt.timezone.utc)
        self.assertEqual(publisher.due_time("2026-01-01T17:00:00Z", now), "2026-01-01T18:20:00Z")
