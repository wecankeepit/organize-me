"""The choice of what to read, and the sharing of answers."""
import random
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(REPO), str(REPO / "examples" / "invented")]
import try_reading  # noqa: E402
from organize_me.understand import Evidence, Understanding  # noqa: E402

DAY = 86400


def run(files, truth, readings, batch=5):
    u, done = Understanding(files), []
    while len(done) < readings:
        chosen = u.next(min(batch, readings - len(done)))
        if not chosen:
            break
        for i in chosen:
            u.tell(i, truth[i])
        done += chosen
    return u, done


class Choosing(unittest.TestCase):
    def test_folders_that_agree_need_few_readings(self):
        files = [("%s/IMG_%04d.jpg" % (who, i), i * DAY, 1, 1) for who in ("Wren", "Tobias") for i in range(500)]
        truth = [{"person": f[0].split("/")[0]} for f in files]
        u, done = run(files, truth, 30)
        self.assertEqual(len(done), len(set(done)))
        self.assertTrue(all(u.answer(i)["person"][0] == truth[i]["person"] for i in range(len(files))))

    def test_a_gap_in_time_divides_a_folder(self):
        files = [("misc/IMG_%04d.jpg" % i, (i if i < 300 else i + 900) * DAY, 1, 1) for i in range(600)]
        truth = [{"event": "Wedding" if i < 300 else "Trip"} for i in range(600)]
        u, _ = run(files, truth, 30)
        right = sum(u.answer(i).get("event", [None])[0] == truth[i]["event"] for i in range(600))
        self.assertGreater(right, 560)      # an event is not told to files far from every reading of it

    def test_an_event_stays_on_its_days(self):
        files = [("album/IMG_%04d.jpg" % i, 1e9 + (400 if i < 40 else 0 if i < 160 else 90) * DAY + i, 1, 1) for i in range(200)]
        u = Understanding(files)
        for i in (50, 90, 130):
            u.tell(i, {"event": "Lake day", "person": "Wren"})
        self.assertEqual([i for i in range(200) if "event" in u.answer(i)], list(range(40, 160)))
        self.assertIn("person", u.answer(199))

    def test_a_heap_shares_nothing(self):
        files = [("heap/file%05d.doc" % i, 0, 1, 1) for i in range(400)]
        truth = [{"person": "Person %d" % (i * 7919 % 13)} for i in range(400)]
        u, done = run(files, truth, 80)
        shared = [u.answer(i) for i in range(400) if i not in done]
        self.assertLess(sum(bool(a) for a in shared), 20)
        self.assertEqual(u.answer(done[0])["person"], (truth[done[0]]["person"], 1.0, "read"))

    def test_every_file_is_read_once_and_then_it_ends(self):
        files = [("a/%d.txt" % i, i, 1, 1) for i in range(40)]
        u, done = run(files, [{"x": str(i % 3)} for i in range(40)], 1000)
        self.assertEqual(sorted(done), list(range(40)))
        self.assertEqual(u.next(5), [])

    def test_unreadable_files_do_not_hold_it_up(self):
        files = [("a/%d.txt" % i, i, 1, 1) for i in range(30)]
        _, done = run(files, [None] * 30, 1000)
        self.assertLess(len(done), 10)

    def test_a_group_that_cannot_be_made_out_is_left_alone(self):
        files = [("old/f%05d.jpg" % i, i * DAY, 1, 1) for i in range(5000)] + [("papers/%s/p%d.doc" % (who, i), i * DAY, 1, 1) for who in ("Wren", "Agnes") for i in range(60)]
        truth = [None] * 5000 + [{"person": f[0].split("/")[1]} for f in files[5000:]]
        u, done = run(files, truth, 400)
        self.assertLess(sum(i < 5000 for i in done), 30)
        self.assertGreater(sum(u.answer(i).get("person", [0])[0] == truth[i]["person"] for i in range(5000, 5120)), 110)

    def test_a_field_that_was_not_looked_for_is_no_vote(self):
        files = [("a/IMG_%04d.jpg" % i, i * DAY, 1, 1) for i in range(100)]
        u, _ = run(files, [{"home": "here"} if i % 3 else {"home": "here", "event": "Trip"} for i in range(100)], 12)
        self.assertEqual(u.answer(next(i for i in range(100) if i not in u.told))["event"][0], "Trip")

    def test_an_answer_stays_in_its_surroundings(self):
        files, truth, readable = try_reading.messy()
        for tries, most in ((50, 30), (300, 120)):
            for seed in range(3):
                read, right, wrong = try_reading.shared(files, truth, readable, tries, seed)
                self.assertLess(wrong, most, (tries, seed))
                self.assertGreater(right, 1500, (tries, seed))

    def test_a_part_that_only_its_names_set_apart(self):
        words = ("minutes", "budget", "meeting", "question")
        files = [("mail/Orchard/%s %d.eml" % (words[i % 4] if i % 15 else "Pond " + words[i % 4], i), i * DAY, 1, 1) for i in range(900)]
        truth = [{"project": "Orchard" if i % 15 else "Pond survey"} for i in range(900)]
        u = Understanding(files)
        plain = [i for i in range(900) if i % 15][:8]
        for i in plain:
            u.tell(i, truth[i])
        self.assertEqual(u.answer(0), {}, "nobody has read about the pond yet")
        self.assertEqual(u.answer(700)["project"][0], "Orchard")
        self.assertIn(u.next(1, 1.0)[0] % 15, (0,), "so that is what to read")
        for i in (15, 30, 45):
            u.tell(i, truth[i])
        self.assertEqual(u.answer(0)["project"][0], "Pond survey")
        self.assertEqual(u.answer(700)["project"][0], "Orchard")

    def test_the_count_and_the_gate_agree(self):
        files, truth, readable = try_reading.messy()
        u = Understanding([f[:4] for f in files])
        while True:
            left = u.still_to_read(5)
            chosen = u.next(20, 5)
            self.assertEqual(not chosen, not left)
            if len(chosen) < 20:
                self.assertTrue(u.reached)
            if not chosen:
                break
            for i in chosen:
                u.tell(i, truth[i] if readable[i] else None)

    def test_how_far_an_answer_reaches(self):
        e = Evidence()
        for path in ("work/atlas/a/1", "work/atlas/a/2", "work/atlas/b/1"):
            e.add(path, {"project": "Garden atlas", "person": "Hugo"})
        self.assertTrue(e.reaches("work/atlas/a", "project", "Garden atlas"))
        self.assertFalse(e.reaches("work/atlas/a", "person", "Hugo"), "two are too few for a person")
        self.assertFalse(e.reaches("work/atlas/b", "project", "Garden atlas"), "one is too few")
        self.assertFalse(e.reaches("work/atlas/c", "project", "Garden atlas"), "two branches say nothing about a third")
        e.add("work/atlas/d/1", {"project": "Garden atlas"})
        self.assertTrue(e.reaches("work/atlas/c", "project", "Garden atlas"))
        self.assertFalse(e.reaches("work/lessons", "project", "Garden atlas"))
        e = Evidence({"work/Harrow Clay": 900, "work/Harrow Clay/private": 400, "work/Harrow Clay/2010": 40})
        for n in range(2):
            e.add("work/Harrow Clay/2009/%d" % n, {"project": "Harrow Clay"})
        self.assertTrue(e.reaches("work/Harrow Clay/2010/bills", "project", "Harrow Clay"), "the folder bears its name")
        self.assertFalse(e.reaches("work/Harrow Clay/private", "project", "Harrow Clay"), "a large branch needs a reading of its own")

    def test_weight_and_cost_decide_what_comes_first(self):
        files = [("cheap/%d.txt" % i, i, 1, 1) for i in range(50)] + [("dear/%d.mov" % i, i, 1, 100) for i in range(50)]
        truth = [{"x": f[0][:4]} for f in files]
        _, done = run(files, truth, 30)
        self.assertGreater(sum(i < 50 for i in done[10:]), 15)
        self.assertEqual(Understanding(files).next(5, least_gain=1e9), [])

    def test_a_small_mixed_folder_is_read_to_its_end_wherever_its_gaps_lie(self):
        """The widest gap in time divides such a folder. That its files differ is often learned in one part, and counts in the others too."""
        for size in (5, 8, 12):
            for seed in range(40):
                made, chance = 1e9, random.Random(seed)
                files = []
                for n in range(size):
                    made += chance.random()
                    files.append(("House/Loose/note%d.txt" % n, made, 1, 1))
                u, read = Understanding(files), 0
                while True:
                    chosen = u.next(5, 0.3)
                    if not chosen:
                        break
                    read += len(chosen)
                    for i in chosen:
                        u.tell(i, {"project": "matter %d" % i})
                self.assertEqual(read, size, "gaps drawn with %d" % seed)

    def test_nothing_to_do(self):
        self.assertEqual(Understanding([]).next(5), [])


class Invented(unittest.TestCase):
    def average(self, files, truth, readings, runs=5):
        found = [try_reading.planned(files, truth, [readings], seed=s)[0] for s in range(runs)]
        return [sum(f[k] for f in found) / runs for k in (0, 1)]

    def test_better_than_reading_at_random(self):
        files, truth = try_reading.items()
        right, wrong = self.average(files, truth, 200)
        self.assertGreater(right, 0.87)
        self.assertLess(wrong, 0.05)
        right, wrong = self.average(try_reading.muddled(files, 1 / 3), truth, 400)
        self.assertGreater(right, 0.55)
        self.assertLess(wrong, 0.08)


if __name__ == "__main__":
    unittest.main()
