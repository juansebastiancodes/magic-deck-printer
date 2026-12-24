import unittest

from decklist import parse_decklist


class TestDecklist(unittest.TestCase):
    def test_moxfield(self):
        rows = parse_decklist(
            "\ufeff1 Jace, the Mind Sculptor (WWK) 31 *F*\r\n"
            "1 Godzilla, King of the Monsters / Zilortha, Strength Incarnate (IKO) 275 *F* #Draw\r\n"
            "1 Beast Within (PLST) BBD-190\r\n"
            "2 Island (XLN) 265 *E* #!Commander\r\n"
        )
        self.assertEqual(rows, [
            dict(line=1, qty=1, name="Jace, the Mind Sculptor", set="WWK", collector="31"),
            dict(line=2, qty=1, name="Godzilla, King of the Monsters / Zilortha, Strength Incarnate",
                 set="IKO", collector="275"),
            dict(line=3, qty=1, name="Beast Within", set="PLST", collector="BBD-190"),
            dict(line=4, qty=2, name="Island", set="XLN", collector="265"),
        ])

    def test_zones_comments_and_duplicates(self):
        rows = parse_decklist(
            "About\nName My deck\nFormat Standard\n\nCommander\n1 Jodah, the Unifier\n"
            "// Mainboard\nDeck\n# Lands\n2 Island\n[Sideboard]\nSB: 1 Island\n"
            "Creatures (1)\n1 Delver of Secrets // Insectile Aberration\n"
        )
        self.assertEqual([(r["line"], r["qty"], r["name"]) for r in rows], [
            (6, 1, "Jodah, the Unifier"), (10, 2, "Island"), (12, 1, "Island"),
            (14, 1, "Delver of Secrets // Insectile Aberration"),
        ])

    def test_other_formats(self):
        cases = [
            ("1x Arcane Signet (cmm) 300 [Ramp]", 1, "Arcane Signet", "cmm", "300"),
            ("1x Atraxa (C16) 28 [Commander{top}]", 1, "Atraxa", "C16", "28"),
            ("2 [M11#146] Lightning Bolt", 2, "Lightning Bolt", "M11", "146"),
            ("x3 Beast [tfdn]", 3, "Beast", "tfdn", None),
            ("Beast [tfdn:001a]", 1, "Beast", "tfdn", "001a"),
            ("Swamp x4", 4, "Swamp", None, None),
            ("3 × Llanowar Elves", 3, "Llanowar Elves", None, None),
            ("1 Xander's Lounge (SNC)", 1, "Xander's Lounge", "SNC", None),
            ("Fire // Ice", 1, "Fire // Ice", None, None),
            ("1 +2 Mace", 1, "+2 Mace", None, None),
            ("B.F.M. (Big Furry Monster)", 1, "B.F.M. (Big Furry Monster)", None, None),
            ("2 Isla (M20) 001★ // comentario", 2, "Isla", "M20", "001★"),
        ]
        for text, qty, name, code, collector in cases:
            with self.subTest(text=text):
                self.assertEqual(parse_decklist(text), [
                    dict(qty=qty, name=name, set=code, collector=collector, line=1)
                ])

    def test_invalid_rows_do_not_hide_valid_cards(self):
        rows = parse_decklist("0 Swamp\n-2x Plains\n1.5 Forest\n3\n1 (J25) 13\nIsland")
        self.assertEqual(len(rows), 6)
        for i, row in enumerate(rows[:-1], 1):
            self.assertEqual(i, row["line"])
            self.assertTrue(row["error"])
        self.assertEqual(rows[-1], dict(line=6, qty=1, name="Island", set=None, collector=None))
