"""実家と空き家の試算表 データパイプラインおよび2026年最新税制・解体・墓じまい計算エンジンの自動テスト。"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PIPELINE_DIR))

from cost_calculator import (  # noqa: E402
    calc_brokerage_fee,
    calc_case_comprehensive,
    calc_demolition_cost,
    calc_hakajimai_cost,
    calc_property_tax,
    evaluate_strategy_metrics,
)
from fetch_jikka_stats import (  # noqa: E402
    check_freshness,
    fetch_estat_repair_trends,
    generate_baseline_records,
    load_masters,
    merge_records,
    validate_stat_records,
)


class CostCalculatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.prefectures, cls.tax_rules = load_masters()
        cls.cases = json.loads(
            (PIPELINE_DIR.parent / "data" / "masters" / "property_cases.json").read_text(encoding="utf-8")
        )

    def test_property_tax_6x_and_effective_multiplier(self) -> None:
        # 敷地45坪（約148.8㎡ <= 200㎡小規模住宅用地）：
        # 固定資産税のみ(include_city_tax=False)なら特例1/6 -> 解除後負担調整上限70%でちょうど4.2倍（本則比6.0倍）
        res_fixed_only = calc_property_tax(
            land_tsubo=45.0,
            floor_tsubo=30.0,
            structure="wood",
            building_age_years=40,
            land_price_man_per_tsubo=24.5,
            tax_rules=self.tax_rules,
            include_city_tax=False,
        )
        self.assertAlmostEqual(res_fixed_only["land_tax_multiplier_effective"], 4.2, places=1)
        self.assertAlmostEqual(res_fixed_only["land_tax_multiplier_principle"], 6.0, places=1)
        self.assertGreater(res_fixed_only["extra_tax_5y_effective"], 150000)

    def test_general_residential_land_over_200sqm(self) -> None:
        # 200㎡超（例：150坪＝約495㎡）は一般住宅用地(1/3)が含まれるため倍率が小規模単独より緩やかになる
        res_large = calc_property_tax(
            land_tsubo=150.0,
            floor_tsubo=55.0,
            structure="wood",
            building_age_years=50,
            land_price_man_per_tsubo=15.0,
            tax_rules=self.tax_rules,
            include_city_tax=True,
        )
        self.assertGreater(res_large["land_sqm"], 200.0)
        self.assertGreater(res_large["heavy_effective_total_tax_annual"], res_large["normal_total_tax_annual"])

    def test_demolition_cost_structure_and_asbestos(self) -> None:
        unit_prices = {"wood_man_per_tsubo": 4.8, "steel_man_per_tsubo": 6.3, "rc_man_per_tsubo": 7.8}
        d_wood = calc_demolition_cost(30, "wood", "normal", "normal", False, unit_prices, self.tax_rules)
        d_wood_asb = calc_demolition_cost(30, "wood", "normal", "normal", True, unit_prices, self.tax_rules)
        d_rc = calc_demolition_cost(30, "rc", "normal", "normal", True, unit_prices, self.tax_rules)
        self.assertEqual(d_wood_asb["total_demolition_yen"] - d_wood["total_demolition_yen"], 240000)
        self.assertGreater(d_rc["total_demolition_yen"], d_wood_asb["total_demolition_yen"])

    def test_low_price_brokerage_fee_2024_rule(self) -> None:
        # 800万円以下の空き家等売買仲介手数料は最大33万円（税込）特例
        fee_500m = calc_brokerage_fee(5000000, self.tax_rules)
        self.assertEqual(fee_500m, 330000)
        fee_2000m = calc_brokerage_fee(20000000, self.tax_rules)
        self.assertEqual(fee_2000m, 726000)

    def test_hakajimai_15y_payback(self) -> None:
        res = calc_hakajimai_cost(
            grave_sqm=2.0,
            grave_removal_factor=1.0,
            road_condition="normal",
            is_temple_danka=True,
            annual_keep_cost_yen=98000,
            next_kuyo_type="goshi",
            funeral_grant_yen=50000,
            tax_rules=self.tax_rules,
            years=15,
        )
        self.assertGreater(res["saving_15y_yen"], 800000)
        self.assertLess(res["payback_years"], 6.0)

    def test_hakajimai_unrecoverable_payback_is_none(self) -> None:
        # 現在の年間維持費 <= 改葬先の年間管理料の場合は回収不可（None）となること
        res = calc_hakajimai_cost(
            grave_sqm=2.0,
            grave_removal_factor=1.0,
            road_condition="normal",
            is_temple_danka=True,
            annual_keep_cost_yen=10000,
            next_kuyo_type="nokotsudo",
            funeral_grant_yen=50000,
            tax_rules=self.tax_rules,
            years=15,
        )
        self.assertIsNone(res["payback_years"])

    def test_compare_grave_non_temple_excludes_ridan(self) -> None:
        # 民営霊園・共同墓地は compare 側でも非檀家扱い（離檀料0円）で cases 側と一致すること
        by_slug = {c["slug"]: c for c in self.cases}
        unit_prices = {"wood_man_per_tsubo": 4.8, "steel_man_per_tsubo": 6.3, "rc_man_per_tsubo": 7.8}
        for slug in ("private-cemetery-2sqm-far", "community-kyodo-grave-2sqm"):
            if slug not in by_slug:
                continue
            enriched = {
                **by_slug[slug],
                "calc": calc_case_comprehensive(by_slug[slug], unit_prices, 24.5, self.tax_rules),
            }
            metrics = evaluate_strategy_metrics(enriched, "hakajimai_jumokusou", self.tax_rules)
            self.assertEqual(metrics["initial_outlay_yen"], enriched["calc"]["hakajimai"]["initial_total_yen"])

    def test_non_rebuildable_kaitori_beats_sarachi(self) -> None:
        # 再建築不可物件は解体更地化より建物を残した専門買取の方が手残りが必ず有利
        by_slug = {c["slug"]: c for c in self.cases}
        unit_prices = {"wood_man_per_tsubo": 4.8, "steel_man_per_tsubo": 6.3, "rc_man_per_tsubo": 7.8}
        c_res = calc_case_comprehensive(by_slug["non-rebuildable-wood-25tsubo"], unit_prices, 24.5, self.tax_rules)
        self.assertGreater(
            c_res["disposal"]["kaitori_net_proceeds_yen"],
            c_res["disposal"]["sarachi_net_proceeds_yen"],
        )

    def test_validation_rejects_outlier(self) -> None:
        bad = [
            {
                "date": "2026-11-01",
                "pref_code": "00",
                "pref_name": "全国",
                "wood_man_per_tsubo": 25.0,
                "steel_man_per_tsubo": 28.0,
                "rc_man_per_tsubo": 30.0,
                "repair_index": 120.0,
                "source": "official_excel",
            }
        ]
        with self.assertRaises(ValueError):
            validate_stat_records(bad)


class EstatAndFreshnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.prefectures, cls.tax_rules = load_masters()
        cls.baseline = generate_baseline_records(cls.prefectures, cls.tax_rules)

    def _mock_estat_get(self, missing_pref_codes: set[str] | None = None, months: tuple[str, str] = ("202611", "202612")):
        from unittest.mock import MagicMock

        missing = missing_pref_codes or set()
        area_classes = [
            {"@code": p["estat_city_code"], "@name": p["capital_city"]}
            for p in self.prefectures
        ]
        time_classes = [
            {"@code": f"{m}00", "@name": f"{m[:4]}年{int(m[4:]):d}月"}
            for m in months
        ]
        cat_classes = [
            {"@code": "3172", "@name": "大工手間代"},
            {"@code": "3175", "@name": "塀工事費"},
        ]
        values = []
        for p in self.prefectures:
            if p["code"] in missing:
                continue
            values.append({"@area": p["estat_city_code"], "@time": f"{months[0]}00", "@cat01": "3172", "$": "20000"})
            values.append({"@area": p["estat_city_code"], "@time": f"{months[1]}00", "@cat01": "3172", "$": "20400"})
            values.append({"@area": p["estat_city_code"], "@time": f"{months[0]}00", "@cat01": "3175", "$": "10000"})
            values.append({"@area": p["estat_city_code"], "@time": f"{months[1]}00", "@cat01": "3175", "$": "10100"})

        def fake_get(url: str, params: dict | None = None, timeout: int = 25):
            mock_resp = MagicMock()
            mock_resp.raise_for_status.return_value = None
            if "getStatsList" in url:
                mock_resp.json.return_value = {
                    "GET_STATS_LIST": {
                        "DATALIST_INF": {
                            "TABLE_INF": [{"@id": "0003421913", "UPDATED_DATE": "2026-12-20"}]
                        }
                    }
                }
            elif "getMetaInfo" in url:
                mock_resp.json.return_value = {
                    "GET_META_INFO": {
                        "METADATA_INF": {
                            "CLASS_INF": {
                                "CLASS_OBJ": [
                                    {"@id": "area", "CLASS": area_classes},
                                    {"@id": "time", "CLASS": time_classes},
                                    {"@id": "cat01", "CLASS": cat_classes},
                                ]
                            }
                        }
                    }
                }
            elif "getStatsData" in url:
                mock_resp.json.return_value = {
                    "GET_STATS_DATA": {"STATISTICAL_DATA": {"DATA_INF": {"VALUE": values}}}
                }
            return mock_resp

        return fake_get

    def test_estat_normal_fetch_and_priority_merge(self) -> None:
        from unittest.mock import patch

        existing_latest = [r for r in self.baseline if r["date"] == "2026-11-01"]
        with patch("fetch_jikka_stats.requests.get", side_effect=self._mock_estat_get()):
            new_recs = fetch_estat_repair_trends(
                "dummy-app-id",
                self.prefectures,
                self.tax_rules,
                existing_records=existing_latest,
            )
        self.assertEqual(len(new_recs), 48)
        self.assertTrue(all(r["date"] == "2026-12-01" for r in new_recs))
        self.assertTrue(all(r["source"] == "estat_api" for r in new_recs))
        merged = merge_records(self.baseline, new_recs)
        validate_stat_records(merged)

        # priority: official_excel > estat_api > baseline_public
        base_dec = [{**new_recs[0], "wood_man_per_tsubo": 4.0, "source": "baseline_public"}]
        excel_dec = [{**new_recs[0], "wood_man_per_tsubo": 5.0, "source": "official_excel"}]
        m1 = merge_records(base_dec, [new_recs[0]])
        self.assertEqual(m1[0]["source"], "estat_api")
        m2 = merge_records(excel_dec, [new_recs[0]])
        self.assertEqual(m2[0]["source"], "official_excel")

    def test_estat_missing_cities_fallback_to_national_rate(self) -> None:
        from unittest.mock import patch

        existing_latest = [r for r in self.baseline if r["date"] == "2026-11-01"]
        missing = {"01", "02", "03", "46", "47"}
        with patch("fetch_jikka_stats.requests.get", side_effect=self._mock_estat_get(missing_pref_codes=missing)):
            new_recs = fetch_estat_repair_trends(
                "dummy-app-id",
                self.prefectures,
                self.tax_rules,
                existing_records=existing_latest,
            )
        self.assertEqual(len(new_recs), 48)
        codes = {r["pref_code"] for r in new_recs}
        self.assertTrue(missing.issubset(codes))
        self.assertIn("00", codes)

    def test_estat_no_newer_month_returns_empty(self) -> None:
        from unittest.mock import patch

        existing_latest = [r for r in self.baseline if r["date"] == "2026-11-01"]
        with patch("fetch_jikka_stats.requests.get", side_effect=self._mock_estat_get(months=("202610", "202611"))):
            new_recs = fetch_estat_repair_trends(
                "dummy-app-id",
                self.prefectures,
                self.tax_rules,
                existing_records=existing_latest,
            )
        self.assertEqual(new_recs, [])

    def test_validation_rejects_jump_and_structure_inversion(self) -> None:
        latest_48 = [dict(r) for r in self.baseline if r["date"] == "2026-11-01"]
        # 構造単価逆転 (wood >= steel)
        inverted = [dict(r) for r in latest_48]
        inverted[0]["wood_man_per_tsubo"] = 7.0
        inverted[0]["steel_man_per_tsubo"] = 6.5
        with self.assertRaises(ValueError):
            validate_stat_records(inverted)

        # 前月比 +1.5万円超急変
        jumped = []
        for r in latest_48:
            nr = dict(r)
            nr["date"] = "2026-12-01"
            if nr["pref_code"] == "00":
                nr["wood_man_per_tsubo"] = round(nr["wood_man_per_tsubo"] + 1.8, 2)
                nr["steel_man_per_tsubo"] = round(nr["steel_man_per_tsubo"] + 1.8, 2)
                nr["rc_man_per_tsubo"] = round(nr["rc_man_per_tsubo"] + 1.8, 2)
            jumped.append(nr)
        with self.assertRaises(ValueError):
            validate_stat_records(latest_48 + jumped)

    def test_freshness_check_ok_warn_and_strict(self) -> None:
        import datetime as dt

        latest_48 = [r for r in self.baseline if r["date"] == "2026-11-01"]
        ok, age, _ = check_freshness(latest_48, max_age_days=60, strict=False, today=dt.date(2026, 12, 19))
        self.assertTrue(ok)
        self.assertEqual(age, 48)

        ok_warn, age_warn, _ = check_freshness(latest_48, max_age_days=30, strict=False, today=dt.date(2026, 12, 19))
        self.assertFalse(ok_warn)
        self.assertEqual(age_warn, 48)

        with self.assertRaises(RuntimeError):
            check_freshness(latest_48, max_age_days=30, strict=True, today=dt.date(2026, 12, 19))


class DatasetOutputTests(unittest.TestCase):
    def test_generated_site_datasets(self) -> None:
        data_dir = PIPELINE_DIR.parent / "site" / "src" / "data"
        self.assertTrue((data_dir / "meta.json").exists())
        prefectures = json.loads((data_dir / "prefectures.json").read_text(encoding="utf-8"))
        cases = json.loads((data_dir / "property_cases.json").read_text(encoding="utf-8"))
        pairs = json.loads((data_dir / "compare_pairs.json").read_text(encoding="utf-8"))
        self.assertEqual(len(prefectures), 47)
        self.assertEqual(len(cases), 40)
        self.assertEqual(len(pairs), 24)
        detail_files = list((data_dir / "pref_detail").glob("*.json"))
        self.assertEqual(len(detail_files), 47)

        # 地方農家住宅55坪は解体費用倒れとなるため専門買取が更地解体より有利になること
        by_case = {c["slug"]: c for c in cases}
        kominka_disp = by_case["kominka-farm-55tsubo-age60"]["calc"]["disposal"]
        self.assertGreater(
            kominka_disp["kaitori_net_proceeds_yen"],
            kominka_disp["sarachi_net_proceeds_yen"],
        )

        # 墓じまい同士の比較では回収年数(payback_years)がNoneになること
        by_pair = {p["slug"]: p for p in pairs}
        self.assertIsNone(by_pair["hakajimai-goshi-vs-jumokusou-vs-nokotsudo"]["payback_years"])
        self.assertIsNone(by_pair["public-cemetery-vs-temple-danka-hakajimai"]["payback_years"])
        self.assertIsNotNone(by_pair["temple-grave-keep-15y-vs-hakajimai-jumokusou"]["payback_years"])

        # 区分マンションの最適戦略ラベルに「解体」「更地」が混入しないこと
        mansion = by_case["old-mansion-70sqm-age42"]
        self.assertNotIn("更地", mansion["calc"]["disposal"]["best_strategy_label"])
        self.assertNotIn("解体", mansion["calc"]["disposal"]["best_strategy_label"])

        # 通常ケースの買取額が単純42%固定ではなく解体費控除の計算値を反映していること
        std_wood = by_case["wood-30tsubo-age40"]["calc"]["disposal"]
        self.assertGreater(std_wood["kaitori_net_proceeds_yen"], round(std_wood["land_market_yen"] * 0.42))

        # 比較ペアの論理整合（木造30坪 vs 軽量鉄骨32坪は木造が解体安、売主解体 vs 買主解体は買主解体が有利）
        self.assertEqual(by_pair["wood-30tsubo-vs-steel-32tsubo-demolition"]["winner_side"], "A")
        self.assertEqual(by_pair["wood-35tsubo-vs-rc-35tsubo-demolition"]["winner_side"], "A")
        self.assertEqual(by_pair["normal-road-vs-narrow-road-demolition"]["winner_side"], "A")
        self.assertEqual(by_pair["seller-demolition-vs-buyer-demolition-3000man"]["winner_side"], "B")

        # 実家＋墓じまい一括ケースは has_grave_bundle=True かつ都道府県レンジも合算であること
        bundle = by_case["jikka-and-grave-bundle-30tsubo"]
        self.assertTrue(bundle.get("has_grave_bundle"))
        self.assertGreater(bundle["pref_cost_range"]["cheapest_cost_yen"], bundle["calc"]["demolition"]["total_demolition_yen"])

        # 共有名義・孤独死など訳あり実家は更地仲介より専門買取が有利になること
        for wakeari_slug in ("shared-inheritance-undivided-32tsubo", "stigmatized-lonely-death-28tsubo"):
            w_disp = by_case[wakeari_slug]["calc"]["disposal"]
            self.assertGreater(w_disp["kaitori_net_proceeds_yen"], w_disp["sarachi_net_proceeds_yen"])

    def test_dist_internal_links_if_built(self) -> None:
        import re

        dist_dir = PIPELINE_DIR.parent / "site" / "dist"
        if not dist_dir.exists():
            return
        html_files = list(dist_dir.rglob("*.html"))
        indexable_html_files = [hf for hf in html_files if hf.name != "404.html"]
        sitemap_xml = (dist_dir / "sitemap.xml").read_text(encoding="utf-8")
        sitemap_locs = re.findall(r"<loc>([^<]+)</loc>", sitemap_xml)
        self.assertEqual(len(indexable_html_files), len(sitemap_locs))
        self.assertGreaterEqual(len(indexable_html_files), 135)
        for hf in html_files:
            text = hf.read_text(encoding="utf-8")
            for m in re.finditer(r'href="(/[^"#?]*)"', text):
                href = m.group(1)
                if href.startswith("//"):
                    continue
                target = dist_dir / href.lstrip("/")
                if target.is_dir() or not target.suffix:
                    target = target / "index.html"
                self.assertTrue(target.exists(), f"リンク切れ検知: {hf} -> {href}")

    def test_dist_faq_schema_is_visible_in_html(self) -> None:
        import html as html_lib
        import re

        dist_dir = PIPELINE_DIR.parent / "site" / "dist"
        if not dist_dir.exists():
            return
        html_files = list(dist_dir.rglob("*.html"))
        faq_pages_checked = 0
        has_org_schema = False

        for hf in html_files:
            raw = hf.read_text(encoding="utf-8")
            ld_blocks = re.findall(
                r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
                raw,
                flags=re.DOTALL,
            )
            visible = re.sub(r"<script\b.*?</script>|<style\b.*?</style>", " ", raw, flags=re.DOTALL)
            visible = re.sub(r"<[^>]+>", " ", visible)
            visible = re.sub(r"\s+", " ", html_lib.unescape(visible))

            self.assertNotRegex(visible, r"\bNaN\b", f"可視HTMLにNaN露出: {hf}")
            self.assertNotRegex(visible, r"\bundefined\b", f"可視HTMLにundefined露出: {hf}")

            for block in ld_blocks:
                data = json.loads(block)
                items = data if isinstance(data, list) else [data]
                for obj in items:
                    if obj.get("@type") == "Organization" and hf == dist_dir / "index.html":
                        has_org_schema = True
                    if obj.get("@type") == "Dataset":
                        self.assertTrue(obj.get("creator"), f"Dataset JSON-LDにcreatorなし: {hf}")
                        self.assertTrue(obj.get("license"), f"Dataset JSON-LDにlicenseなし: {hf}")
                    if obj.get("@type") == "FAQPage":
                        faq_pages_checked += 1
                        entities = obj.get("mainEntity", [])
                        self.assertGreater(len(entities), 0, f"FAQPageが空: {hf}")
                        for q in entities:
                            q_name = q.get("name", "")
                            self.assertIn(q_name, visible, f"非表示FAQ検知: {hf} -> {q_name}")

        self.assertEqual(faq_pages_checked, 128)
        self.assertTrue(has_org_schema, "トップページにOrganization JSON-LDがありません")

    def test_pref_subsidies_master_and_payload_isolation(self) -> None:
        root = PIPELINE_DIR.parent
        masters = json.loads((root / "data" / "masters" / "prefectures.json").read_text(encoding="utf-8"))
        subsidies = json.loads((root / "data" / "masters" / "pref_subsidies.json").read_text(encoding="utf-8"))
        expected_slugs = {p["slug"] for p in masters}
        self.assertEqual(set(subsidies.keys()), expected_slugs)
        self.assertEqual(len(subsidies), 47)

        for slug, info in subsidies.items():
            for key in ("municipality", "program_name", "department", "official_url", "verified_date"):
                self.assertTrue(str(info.get(key, "")).strip(), f"{slug}: {key} が空です")
            self.assertTrue(info["official_url"].startswith("https://"), f"{slug}: URLがhttps://開始ではありません")
            self.assertNotIn("vertexaisearch", info["official_url"], f"{slug}: リダイレクトURL混入")
            if info["has_demolition_subsidy"]:
                self.assertGreater(float(info["max_amount_man"]), 0, f"{slug}: max_amount_man が0以下")
                self.assertTrue(str(info.get("subsidy_rate_label", "")).strip(), f"{slug}: subsidy_rate_label が空")

        # ペイロード分離検証：prefectures.json に subsidy_info を混入させない
        site_prefs = json.loads((root / "site" / "src" / "data" / "prefectures.json").read_text(encoding="utf-8"))
        for p in site_prefs:
            self.assertNotIn("subsidy_info", p, f"prefectures.jsonにsubsidy_infoが混入: {p['slug']}")

        # pref_detail/*.json 全47件に subsidy_info が格納されていること
        detail_dir = root / "site" / "src" / "data" / "pref_detail"
        for slug in expected_slugs:
            detail = json.loads((detail_dir / f"{slug}.json").read_text(encoding="utf-8"))
            self.assertIn("subsidy_info", detail, f"pref_detail/{slug}.json に subsidy_info がありません")

    def test_dist_inbound_links_and_llms_coverage(self) -> None:
        import re

        dist_dir = PIPELINE_DIR.parent / "site" / "dist"
        if not dist_dir.exists():
            return
        pages: dict[str, int] = {}
        for hf in dist_dir.rglob("*.html"):
            if hf.name == "404.html":
                continue
            rel = hf.relative_to(dist_dir).parent.as_posix()
            url = "/" if rel == "." else f"/{rel}/"
            pages[url] = 0

        for hf in dist_dir.rglob("*.html"):
            if hf.name == "404.html":
                continue
            rel = hf.relative_to(dist_dir).parent.as_posix()
            src = "/" if rel == "." else f"/{rel}/"
            hrefs = set(re.findall(r'href="(/[^"#?]*)"', hf.read_text(encoding="utf-8")))
            for h in hrefs:
                if h.startswith("//"):
                    continue
                u = h if h.endswith("/") else f"{h}/"
                if u in pages and u != src:
                    pages[u] += 1

        low = [(u, c) for u, c in sorted(pages.items()) if c < 3]
        self.assertEqual(low, [], f"被リンク3本未満のページを検知: {low}")

        llms = (dist_dir / "llms.txt").read_text(encoding="utf-8")
        expected_guides = [
            "/guide/sarachi-vs-furuya-breakeven/",
            "/guide/akiya-6x-tax-reform/",
            "/guide/sozoku-toki-penalty-3000man/",
            "/guide/kaitai-cost-asbestos/",
            "/guide/jikka-kataduke-ihin-cost/",
            "/guide/kaitai-subsidy-guide/",
            "/guide/kokko-kizoku-cost-guide/",
            "/guide/hakajimai-cost-15year-payback/",
        ]
        for g in expected_guides:
            self.assertIn(g, llms, f"llms.txtにガイドURL欠落: {g}")
        masters = json.loads((PIPELINE_DIR.parent / "data" / "masters" / "prefectures.json").read_text(encoding="utf-8"))
        for p in masters:
            self.assertIn(f"/pref/{p['slug']}/", llms, f"llms.txtに都道府県URL欠落: {p['slug']}")


if __name__ == "__main__":
    unittest.main()
