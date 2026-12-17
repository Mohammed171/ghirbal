# -*- coding: utf-8 -*-
"""Tests for the غِرْبال collector: dates, classification, countries, links."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import collect  # noqa: E402


class TestDates(unittest.TestCase):
    def test_rfc822(self):
        d = collect.parse_date("Thu, 17 Dec 2026 10:29:14 GMT")
        self.assertEqual(d.isoformat(), "2026-12-17T10:29:14+00:00")

    def test_iso_atom(self):
        d = collect.parse_date("2026-12-17T05:31:42Z")
        self.assertEqual(d.year, 2026)

    def test_arabic_youm7(self):
        d = collect.parse_date("الخميس، 17 ديسمبر 2026 12:37 م")
        self.assertEqual((d.year, d.month, d.day, d.hour), (2026, 12, 17, 12))

    def test_arabic_pm(self):
        d = collect.parse_date("الخميس، 17 ديسمبر 2026 3:05 م")
        self.assertEqual(d.hour, 15)

    def test_garbage(self):
        self.assertIsNone(collect.parse_date("not a date"))
        self.assertIsNone(collect.parse_date(""))


class TestTopics(unittest.TestCase):
    def test_english_climate(self):
        t = collect.classify("Egypt's carbon emissions and climate finance", None)
        self.assertIn("climate", t)

    def test_arabic_water(self):
        t = collect.classify("مصر تبحث أزمة المياه وتأثير سد النهضة على الري", None)
        self.assertIn("water", t)

    def test_arabic_agriculture(self):
        t = collect.classify("وزير الزراعة يتابع مشروعات الأمن الغذائي والمحاصيل", None)
        self.assertIn("agriculture", t)

    def test_biodiversity(self):
        t = collect.classify("محمية طبيعية جديدة لحماية التنوع البيولوجي والطيور المهاجرة", None)
        self.assertIn("biodiversity", t)

    def test_multiple_topics(self):
        t = collect.classify("Solar power and water desalination in the desert", None)
        self.assertIn("energy", t)
        self.assertIn("water", t)

    def test_no_topic(self):
        self.assertEqual(collect.classify("Gold prices rise in Cairo", None), [])


class TestCountries(unittest.TestCase):
    def test_egypt_arabic(self):
        c, _ = collect.find_countries("وزارة البيئة في القاهرة تعلن خطة")
        self.assertIn("EG", c)

    def test_nigeria_is_not_niger(self):
        c, _ = collect.find_countries("Lagos begins a new water scheme in Nigeria")
        self.assertIn("NG", c)
        self.assertNotIn("NE", c)

    def test_kenya(self):
        c, _ = collect.find_countries("Nairobi farmers face a drought in Kenya")
        self.assertIn("KE", c)

    def test_region(self):
        _, r = collect.find_countries("Floods across the Sahel displace thousands")
        self.assertIn("sahel", r)


class TestRelevance(unittest.TestCase):
    def test_strong_signal_arabic(self):
        self.assertTrue(collect.has_strong_signal("التلوث في نهر النيل"))

    def test_strong_signal_english(self):
        self.assertTrue(collect.has_strong_signal("Air quality worsens in Cairo"))

    def test_weak_signal(self):
        self.assertFalse(collect.has_strong_signal("Rivers boat mishap leaves five dead"))


class TestLinks(unittest.TestCase):
    def test_strips_tracking(self):
        u = collect.norm_link("https://x.com/a?utm_source=rss&utm_medium=feed&id=7#top")
        self.assertEqual(u, "https://x.com/a?id=7")

    def test_id_is_stable(self):
        self.assertEqual(collect.item_id("https://x.com/a", "A"),
                         collect.item_id("https://x.com/a?utm_source=rss", "A"))

    def test_title_key_normalises_arabic(self):
        self.assertEqual(collect.title_key("مصر  تُطلق خطة!"), collect.title_key("مصر تطلق خطة"))


class TestFeedParsing(unittest.TestCase):
    RSS = b"""<?xml version="1.0"?><rss><channel><item>
      <title>Nile dam talks resume</title>
      <link>https://example.org/a?utm_source=rss</link>
      <pubDate>Thu, 17 Dec 2026 08:00:00 GMT</pubDate>
      <description>&lt;p&gt;Water talks in Cairo&lt;/p&gt;</description>
      </item></channel></rss>"""

    ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><entry>
      <title>Kenya drought</title><link rel="alternate" href="https://example.org/b"/>
      <published>2026-12-17T05:31:42Z</published><summary>Pastoralists in the north</summary>
      </entry></feed>"""

    def test_rss(self):
        rows = collect.parse_feed(self.RSS)
        self.assertEqual(rows[0]["title"], "Nile dam talks resume")
        self.assertEqual(rows[0]["summary"], "Water talks in Cairo")

    def test_atom(self):
        rows = collect.parse_feed(self.ATOM)
        self.assertEqual(rows[0]["link"], "https://example.org/b")
        self.assertEqual(rows[0]["title"], "Kenya drought")


if __name__ == "__main__":
    unittest.main()
