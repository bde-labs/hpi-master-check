import csv
import io
import os
import subprocess
import sys
import unittest

from hpi_master_check import rules
from hpi_master_check.errors import InputError
from hpi_master_check.evaluate import evaluate
from hpi_master_check.master import parse_master_text
from hpi_master_check.textio import decode_utf8, parse_line, split_lines

HEADER = "hpi_type,hpi_flavor,frequency,level,place_name,place_id,yr,period,index_nsa,index_sa,rstderr,note"
FIELDS = HEADER.split(",")
DEFAULT = {
    "hpi_type": "traditional", "hpi_flavor": "purchase-only", "frequency": "quarterly",
    "level": "State", "place_name": "Alpha State", "place_id": "XA", "yr": "1991", "period": "1",
    "index_nsa": "100.00", "index_sa": "100.00", "rstderr": "", "note": "",
}
PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def row(**changes):
    values = dict(DEFAULT)
    for key, value in changes.items():
        values[key] = value
    return ",".join(values[name] for name in FIELDS)


def run(*lines):
    text = HEADER + "\n" + "".join(line + "\n" for line in lines)
    return evaluate(parse_master_text(text))


def findings(lines):
    return [line for line in lines if not line.startswith("total ")]


def cli(*args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run([sys.executable, "-B", "-m", "hpi_master_check"] + list(args),
                          cwd=PROJECT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)


class HpiMasterTests(unittest.TestCase):
    def test_default_row_is_clean(self):
        self.assertEqual(run(row()), ([], 0))
        self.assertEqual(run(), ([], 0))

    def test_row_shape_and_quoting(self):
        lines, code = run(row(), ",".join(["a"] * 11))
        self.assertEqual(findings(lines), ["short-row error line 3: 11 fields; 12 expected"])
        self.assertEqual(code, 1)
        lines, _ = run(row() + ",x")
        self.assertEqual(findings(lines), ["long-row error line 2: 13 fields; 12 expected"])
        lines, _ = run("")
        self.assertEqual(findings(lines), ["short-row error line 2: 0 fields; 12 expected"])
        for bad in (row(place_name='"Alpha State'), row(place_name='"Alpha" State')):
            with self.subTest(bad=bad):
                lines, code = run(bad)
                self.assertEqual(findings(lines), ["bad-quote error line 2: quoting is not valid CSV"])
                self.assertEqual(code, 1)
        self.assertEqual(run(row(place_name='"Alpha, State"')), ([], 0))
        self.assertEqual(run(row(place_name='"Alpha ""Old"" State"')), ([], 0))
        self.assertEqual(run(row(place_name='Alpha "Old" State')), ([], 0))

    def test_quoted_multiline_fields(self):
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(FIELDS)
        first = [dict(DEFAULT, note="First line\nsecond line")[name] for name in FIELDS]
        second = [dict(DEFAULT, period="2", index_nsa="100.50", index_sa="100.40")[name] for name in FIELDS]
        writer.writerow(first)
        writer.writerow(second)
        rows = parse_master_text(buf.getvalue())
        self.assertEqual([line_no for line_no, _ in rows], [2, 4])
        self.assertEqual(rows[0][1][-1], "First line\nsecond line")
        lines, code = evaluate(rows)
        self.assertEqual(code, 0)
        self.assertEqual(findings(lines), ['note-text info line 2: note "First line\\nsecond line" (rows: 1)'])

        buf_place = io.StringIO()
        writer_place = csv.writer(buf_place, lineterminator="\r\n")
        writer_place.writerow(FIELDS)
        writer_place.writerow([dict(DEFAULT, place_name="Alpha\nState")[name] for name in FIELDS])
        writer_place.writerow([dict(DEFAULT, period="2", place_name="Beta State", index_nsa="100.50", index_sa="100.40")[name] for name in FIELDS])
        lines, code = evaluate(parse_master_text(buf_place.getvalue()))
        self.assertEqual(code, 1)
        self.assertEqual(findings(lines), ["name-conflict error line 4: place_id XA has a different place_name on line 2"])

    def test_enum_words(self):
        cases = [
            ("hpi_type", "Traditional", "bad-type error line 2: hpi_type is not traditional, developmental, distress-free, non-metro or manufactured"),
            ("hpi_type", "traditional ", "bad-type error line 2: hpi_type is not traditional, developmental, distress-free, non-metro or manufactured"),
            ("hpi_flavor", "all-trans", "bad-flavor error line 2: hpi_flavor is not purchase-only, all-transactions or expanded-data"),
            ("frequency", "annual", "bad-frequency error line 2: frequency is not monthly or quarterly"),
            ("level", "County", "bad-level error line 2: level is not USA or Census Division, State, MSA or Puerto Rico"),
        ]
        for field, value, expected in cases:
            with self.subTest(field=field, value=value):
                lines, code = run(row(**{field: value}))
                self.assertEqual(findings(lines), [expected])
                self.assertEqual(code, 1)
        lines, code = run(row(hpi_type="manufactured", hpi_flavor="all-transactions", yr="2000", index_sa=""))
        self.assertEqual(findings(lines), ["undocumented-type info line 2: hpi_type manufactured is not in the FHFA dictionary (rows: 1)"])
        self.assertEqual(code, 0)

    def test_year_and_period(self):
        for yr in ("95", "19911", " 1991", "1991.0", "\uff11\uff19\uff19\uff11"):
            with self.subTest(yr=yr):
                lines, code = run(row(yr=yr))
                self.assertEqual(findings(lines), ["bad-year error line 2: yr is not a four-digit year"])
                self.assertEqual(code, 1)
        bad_period = "bad-period error line 2: period is not 1 to 12 (monthly) or 1 to 4 (quarterly)"
        for period in ("0", "5", "01", "1 ", "12"):
            with self.subTest(period=period):
                self.assertEqual(findings(run(row(period=period))[0]), [bad_period])
        monthly = dict(level="USA or Census Division", place_name="United States", place_id="USA", frequency="monthly")
        self.assertEqual(run(row(period="12", yr="1990", index_nsa="99.50", index_sa="99.40", **monthly), row(**monthly))[1], 0)
        self.assertEqual(findings(run(row(period="13", **monthly))[0]), [bad_period])
        self.assertEqual(findings(run(row(frequency="weekly", period="12"))[0]),
                         ["bad-frequency error line 2: frequency is not monthly or quarterly"])
        self.assertEqual(findings(run(row(frequency="weekly", period="13"))[0]),
                         ["bad-frequency error line 2: frequency is not monthly or quarterly", bad_period])

    def test_place_ids(self):
        good = [("USA or Census Division", "USA"), ("USA or Census Division", "DV_ENC"), ("USA or Census Division", "DV_SA"),
                ("State", "XA"), ("MSA", "99010"), ("Puerto Rico", "PR")]
        bad = [("USA or Census Division", "usa"), ("USA or Census Division", "DV_E"), ("USA or Census Division", "DV_ABCD"),
               ("State", "X"), ("State", "xa"), ("State", "XAB"), ("MSA", "9901"), ("MSA", "990100"), ("MSA", "XA"),
               ("Puerto Rico", "PRX"), ("Puerto Rico", "USA")]
        for level, place_id in good:
            with self.subTest(level=level, place_id=place_id):
                self.assertTrue(rules.place_id_ok(level, place_id))
        for level, place_id in bad:
            with self.subTest(level=level, place_id=place_id):
                self.assertFalse(rules.place_id_ok(level, place_id))
        lines, code = run(row(level="MSA", place_id="9901"))
        self.assertEqual(findings(lines), ["bad-place-id error line 2: place_id does not fit level MSA"])
        self.assertEqual(code, 1)

    def test_monthly_scope(self):
        lines, code = run(row(frequency="monthly"))
        self.assertEqual(findings(lines), ["monthly-scope error line 2: monthly rows exist only for traditional purchase-only USA or Census Division"])
        self.assertEqual(code, 1)
        usa = dict(level="USA or Census Division", place_name="United States", place_id="USA")
        self.assertEqual(run(row(frequency="monthly", **usa)), ([], 0))
        lines, _ = run(row(frequency="monthly", hpi_flavor="expanded-data", **usa))
        self.assertEqual(findings(lines)[0], "monthly-scope error line 2: monthly rows exist only for traditional purchase-only USA or Census Division")

    def test_duplicate_key_and_name_conflict(self):
        lines, code = run(row(), row(period="2", index_nsa="100.50", index_sa="100.40"), row(index_nsa="100.10"))
        self.assertEqual(findings(lines), ["duplicate-key error line 4: same key as line 2"])
        self.assertEqual(code, 1)
        lines, code = run(row(), row(period="2", place_name="Alpha Land", index_nsa="100.50", index_sa="100.40"))
        self.assertEqual(findings(lines), ["name-conflict error line 3: place_id XA has a different place_name on line 2"])
        self.assertEqual(code, 1)
        self.assertEqual(run(row(), row(hpi_flavor="expanded-data"))[1], 0)

    def test_period_order(self):
        lines, code = run(row(period="2", index_nsa="100.50", index_sa="100.40"), row())
        self.assertEqual(findings(lines), ["period-order error line 3: 1991 Q1 is not after line 2 (1991 Q2) in the same series",
                                           "base-missing info line 2: series traditional/purchase-only/quarterly/State/XA has no row at base period 1991 Q1"])
        self.assertEqual(code, 1)

    def test_number_formats(self):
        for value in ("0.01", "18.15", "100.00", "1234.56"):
            with self.subTest(value=value):
                self.assertIsNotNone(rules.parse_index(value))
        for value in ("100", "100.0", "100.000", "0.00", "-1.00", "+1.00", "1e2", "01.00", " 100.00", ".50", "100.00 ", "\u0661\u0660\u0660.00"):
            with self.subTest(value=value):
                self.assertIsNone(rules.parse_index(value))
                lines, code = run(row(period="2", index_sa="100.40", index_nsa=value), row())
                self.assertIn("bad-number error line 2: index_nsa is not a number above 0 with two decimals", lines)
                self.assertEqual(code, 1)
        self.assertEqual(rules.parse_rstderr("0.00"), 0)
        self.assertIsNone(rules.parse_rstderr("-0.01"))
        lines, _ = run(row(hpi_flavor="expanded-data", rstderr="0.5"))
        self.assertEqual(findings(lines), ["bad-number error line 2: rstderr is not a number of 0 or more with two decimals"])
        lines, _ = run(row(index_sa="100"))
        self.assertEqual(findings(lines), ["bad-number error line 2: index_sa is not a number above 0 with two decimals"])

    def test_blank_index_and_suppressed(self):
        flavor = dict(hpi_flavor="expanded-data", level="MSA", place_name="Beta Town", place_id="99010")
        lines, code = run(row(**flavor), row(period="2", index_nsa="", index_sa="", note="Note: Index value suppressed for this quarter", **flavor))
        self.assertEqual(findings(lines), ["suppressed info line 3: index_nsa is blank and the note says the value is suppressed",
                                           'note-text info line 3: note "Note: Index value suppressed for this quarter" (rows: 1)'])
        self.assertEqual(code, 0)
        for note in ("", "note: Index value suppressed", " Note: Index value suppressed"):
            with self.subTest(note=note):
                lines, code = run(row(**flavor), row(period="2", index_nsa="", index_sa="", note=note, **flavor))
                self.assertEqual(findings(lines)[0], "blank-index error line 3: index_nsa is blank and the note does not say the value is suppressed")
                self.assertEqual(code, 1)

    def test_sa_presence(self):
        expected = {
            ("traditional", "purchase-only"): True, ("traditional", "expanded-data"): True,
            ("traditional", "all-transactions"): False, ("distress-free", "purchase-only"): True,
            ("developmental", "purchase-only"): True, ("developmental", "all-transactions"): False,
            ("non-metro", "all-transactions"): False, ("non-metro", "purchase-only"): False,
            ("manufactured", "purchase-only"): False, ("manufactured", "all-transactions"): False,
        }
        for (hpi_type, flavor), want in expected.items():
            with self.subTest(hpi_type=hpi_type, flavor=flavor):
                self.assertEqual(rules.sa_expected(hpi_type, flavor), want)
        lines, code = run(row(index_sa=""))
        self.assertEqual(findings(lines), ["sa-presence warning line 2: index_sa is empty; this series has a seasonally adjusted value"])
        self.assertEqual(code, 0)
        lines, code = run(row(hpi_type="non-metro", hpi_flavor="all-transactions", yr="1995"))
        self.assertEqual(findings(lines), ["sa-presence warning line 2: index_sa is filled; this series has no seasonally adjusted value"])
        self.assertEqual(code, 0)
        suppressed_note = "Note: Index value suppressed for this quarter"
        lines, code = run(
            row(hpi_type="manufactured", hpi_flavor="all-transactions", yr="2000", index_sa=""),
            row(hpi_type="manufactured", hpi_flavor="all-transactions", yr="2000", period="2",
                index_nsa="", index_sa="123.45", note=suppressed_note),
        )
        self.assertEqual(findings(lines), [
            "suppressed info line 3: index_nsa is blank and the note says the value is suppressed",
            "sa-presence warning line 3: index_sa is filled; this series has no seasonally adjusted value",
            "undocumented-type info line 2: hpi_type manufactured is not in the FHFA dictionary (rows: 2)",
            'note-text info line 3: note "Note: Index value suppressed for this quarter" (rows: 1)',
        ])
        self.assertEqual(code, 0)
        lines, code = run(
            row(hpi_flavor="all-transactions", yr="1980", index_sa=""),
            row(hpi_flavor="all-transactions", yr="1980", period="2", index_nsa="", index_sa="123.45"),
        )
        self.assertEqual(findings(lines), [
            "blank-index error line 3: index_nsa is blank and the note does not say the value is suppressed",
            "sa-presence warning line 3: index_sa is filled; this series has no seasonally adjusted value",
        ])
        self.assertEqual(code, 1)

    def test_rstderr_scope(self):
        lines, code = run(row(rstderr="0.40"))
        self.assertEqual(findings(lines), ["rstderr-scope warning line 2: rstderr is filled on a row that is not expanded-data"])
        self.assertEqual(code, 0)
        self.assertEqual(run(row(hpi_flavor="expanded-data", rstderr="0.40")), ([], 0))

    def test_base_periods(self):
        self.assertEqual(rules.base_rule("traditional", "purchase-only", "MSA"), (1991, ("index_nsa", "index_sa")))
        self.assertEqual(rules.base_rule("traditional", "expanded-data", "State"), (1991, ("index_nsa", "index_sa")))
        self.assertEqual(rules.base_rule("distress-free", "purchase-only", "MSA"), (1991, ("index_nsa", "index_sa")))
        self.assertEqual(rules.base_rule("traditional", "all-transactions", "State"), (1980, ("index_nsa",)))
        self.assertEqual(rules.base_rule("traditional", "all-transactions", "USA or Census Division"), (1980, ("index_nsa",)))
        self.assertEqual(rules.base_rule("traditional", "all-transactions", "MSA"), (1995, ("index_nsa",)))
        self.assertEqual(rules.base_rule("non-metro", "all-transactions", "State"), (1995, ("index_nsa",)))
        self.assertEqual(rules.base_rule("manufactured", "purchase-only", "USA or Census Division"), (2000, ("index_nsa",)))
        self.assertIsNone(rules.base_rule("traditional", "all-transactions", "Puerto Rico"))
        self.assertIsNone(rules.base_rule("non-metro", "purchase-only", "State"))
        self.assertIsNone(rules.base_rule("developmental", "purchase-only", "Puerto Rico"))
        lines, code = run(row(index_nsa="100.01", index_sa="99.99"))
        self.assertEqual(findings(lines), ["base-not-100 error line 2: index_nsa is 100.01 at base period 1991 Q1; 100.00 expected",
                                           "base-not-100 error line 2: index_sa is 99.99 at base period 1991 Q1; 100.00 expected"])
        self.assertEqual(code, 1)
        at = dict(hpi_flavor="all-transactions", index_sa="")
        self.assertEqual(run(row(yr="1980", **at), row(yr="1980", period="2", index_nsa="100.00", **at)), ([], 0))
        lines, code = run(row(yr="1980", period="2", **at))
        self.assertEqual(findings(lines), ["base-missing info line 2: series traditional/all-transactions/quarterly/State/XA has no row at base period 1980 Q1"])
        self.assertEqual(code, 0)
        lines, code = run(row(hpi_flavor="all-transactions", level="Puerto Rico", place_name="Puerto Rico", place_id="PR", index_sa=""))
        self.assertEqual(findings(lines), ["no-base-rule info line 2: series traditional/all-transactions/quarterly/Puerto Rico/PR has no known base period"])
        self.assertEqual(run(row(hpi_type="developmental", level="Puerto Rico", place_name="Puerto Rico", place_id="PR", yr="1996", index_nsa="97.00", index_sa="97.10")), ([], 0))
        usa = dict(level="USA or Census Division", place_name="United States", place_id="USA", frequency="monthly")
        lines, _ = run(row(period="2", **usa))
        self.assertEqual(findings(lines), ["base-missing info line 2: series traditional/purchase-only/monthly/USA or Census Division/USA has no row at base period 1991-01"])
        lines, code = run(row(index_nsa="100.0"))
        self.assertEqual(findings(lines), ["bad-number error line 2: index_nsa is not a number above 0 with two decimals"])

    def test_gaps_and_stale(self):
        lines, code = run(row(), row(period="2", index_nsa="100.50", index_sa="100.40"), row(period="4", index_nsa="101.00", index_sa="100.90"),
                          row(yr="1992", period="3", index_nsa="102.00", index_sa="101.90"),
                          row(place_id="XB", place_name="Beta State"))
        self.assertEqual(findings(lines), [
            "period-gap warning line 4: series traditional/purchase-only/quarterly/State/XA has no row for 1991 Q3 (missing: 1)",
            "period-gap warning line 5: series traditional/purchase-only/quarterly/State/XA has no row for 1992 Q1 (missing: 2)",
            "stale-series warning line 6: series traditional/purchase-only/quarterly/State/XB ends 1991 Q1; latest quarterly period in the file is 1992 Q3",
        ])
        self.assertEqual(code, 0)
        usa = dict(level="USA or Census Division", place_name="United States", place_id="USA")
        lines, _ = run(row(frequency="monthly", **usa), row(frequency="monthly", period="3", index_nsa="100.50", index_sa="100.40", **usa), row(**usa))
        self.assertEqual(findings(lines), ["period-gap warning line 3: series traditional/purchase-only/monthly/USA or Census Division/USA has no row for 1991-02 (missing: 1)"])

    def test_note_summaries(self):
        expanded = dict(hpi_flavor="expanded-data")
        lines, code = run(row(note="\t", **expanded), row(period="2", index_nsa="100.50", index_sa="100.40", note='Caf\u00e9 "x"', **expanded),
                          row(period="3", index_nsa="100.70", index_sa="100.60", note="\t", **expanded),
                          row(period="4", index_nsa="100.90", index_sa="100.80", note='Caf\u00e9 "x"', **expanded))
        self.assertEqual(lines, ["tab-note info line 2: note is a single tab (rows: 2)",
                                 'note-text info line 3: note "Caf\\u00e9 \\"x\\"" (rows: 2)',
                                 "total note-text: 1", "total tab-note: 1"])
        self.assertEqual(code, 0)
        lines, _ = run(row(note=" \t"))
        self.assertEqual(findings(lines), ['note-text info line 2: note " \\t" (rows: 1)'])

    def test_order_totals_and_exit(self):
        lines, code = run(row(level="MSA", place_id="99", rstderr="1.00"), row(hpi_type="x"), row(index_sa=""))
        self.assertEqual(lines, ["bad-place-id error line 2: place_id does not fit level MSA",
                                 "rstderr-scope warning line 2: rstderr is filled on a row that is not expanded-data",
                                 "bad-type error line 3: hpi_type is not traditional, developmental, distress-free, non-metro or manufactured",
                                 "sa-presence warning line 4: index_sa is empty; this series has a seasonally adjusted value",
                                 "total bad-place-id: 1", "total bad-type: 1", "total rstderr-scope: 1", "total sa-presence: 1"])
        self.assertEqual(code, 1)

    def test_text_decoding_and_header(self):
        data = b"\xef\xbb\xbf" + (HEADER + "\r\n" + row() + "\r\n").encode()
        self.assertEqual([n for n, _ in parse_master_text(decode_utf8(data))], [2])
        self.assertEqual(len(parse_master_text(HEADER + "\n" + row() + "\r\n" + row(period="2"))), 2)
        self.assertEqual(parse_master_text(HEADER + "\n"), [])
        self.assertEqual(split_lines("a\r\nb\nc"), ["a", "b", "c"])
        self.assertEqual(parse_line(""), [])
        self.assertIsNone(parse_line('"a'))
        for data in (b"\xff\xfe", HEADER.encode() + b"\n\xc3"):
            with self.subTest(data=data):
                with self.assertRaises(InputError):
                    decode_utf8(data)
        bad_texts = ["", "\n", HEADER + " ", HEADER.upper(), HEADER + ",x", '"hpi_type"' + HEADER[8:],
                     "\ufeff" + HEADER, "\n" + HEADER, HEADER.replace(",", ";"),
                     HEADER + "\n" + row() + "\r", HEADER + "\r" + row(), HEADER + "\n" + row(place_name="A\x00")]
        for text in bad_texts:
            with self.subTest(text=text[:20]):
                with self.assertRaises(InputError):
                    parse_master_text(text)

    def test_cli_samples(self):
        for name, want in (("clean", 0), ("warn", 0), ("bad", 1)):
            with self.subTest(name=name):
                result = cli(os.path.join("samples", name, "master.csv"))
                with open(os.path.join(PROJECT, "samples", name, "expected.txt"), encoding="utf-8") as handle:
                    self.assertEqual(result.stdout, handle.read())
                self.assertEqual(result.returncode, want)
                self.assertEqual(result.stderr, "")

    def test_cli_exit_codes(self):
        for args in ((os.path.join("samples", "bad", "expected.txt"),), ("no-such-file.csv",), (), ("a.csv", "b.csv"), ("samples",), ("-h",)):
            with self.subTest(args=args):
                result = cli(*args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertNotEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
