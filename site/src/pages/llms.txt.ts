import type { APIRoute } from "astro";
import siteMeta from "../data/meta.json";
import latest from "../data/latest.json";
import prefectures from "../data/prefectures.json";
import propertyCases from "../data/property_cases.json";
import comparePairs from "../data/compare_pairs.json";
import taxRules from "../data/tax_rules.json";

export const GET: APIRoute = ({ site }) => {
  const baseUrl = (site ?? new URL("https://jikka-shisan.com")).toString().replace(/\/$/, "");
  const reform2027 = (taxRules as any).reform_outline_2027;

  // 全カテゴリ網羅で代表ケース抜粋（各カテゴリ最大3件）
  const caseCatOrder = ["wood_standard", "large_rural", "steel_rc", "wakeari", "grave"];
  const pickedCases = caseCatOrder.flatMap((cat) =>
    propertyCases.filter((c) => c.category === cat).slice(0, 3),
  );
  const topCases = pickedCases
    .map((c) => {
      const isGrave = c.structure === "grave";
      const cost =
        isGrave && c.calc.hakajimai
          ? `墓じまい初期総額 ${c.calc.hakajimai.initial_total_yen.toLocaleString("ja-JP")}円 / 約${c.calc.hakajimai.payback_years}年回収`
          : `解体処分総額 ${c.calc.demolition.total_demolition_yen.toLocaleString("ja-JP")}円 / 通常維持費 年${c.calc.maintenance.annual_keep_normal.toLocaleString("ja-JP")}円 / 最適処分 ${c.calc.disposal.best_strategy_label}`;
      return `- ${c.name}: ${baseUrl}/cases/${c.slug}/ （${cost}）`;
    })
    .join("\n");

  // 全カテゴリ網羅で比較抜粋（各カテゴリ最大3件）
  const pairCatOrder = ["disposal_method", "tax_and_timing", "structure_demolition", "hakajimai_choice"];
  const pickedPairs = pairCatOrder.flatMap((cat) =>
    comparePairs.filter((p) => p.category === cat).slice(0, 3),
  );
  const topPairs = pickedPairs
    .map((p) => `- ${p.title}: ${baseUrl}/compare/${p.slug}/ （結論: ${p.verdict_short}）`)
    .join("\n");

  const prefLines = prefectures
    .map(
      (p) =>
        `- ${p.name}（${p.capital_city}）: ${baseUrl}/pref/${p.slug}/ （空き家率 ${p.akiya_rate_pct.toFixed(1)}% / 木造解体 ${p.wood_man_per_tsubo.toFixed(2)}万円/坪）`,
    )
    .join("\n");

  const body = `# 実家と空き家の試算表

> 総務省・国土交通省・厚生労働省の公的統計と最新税制（空き家の固定資産税特例解除・譲渡所得税と3,000万円特別控除・相続登記義務化）にもとづき、全国47都道府県の空き家率・解体坪単価・代表自治体の解体補助金、実家処分・買取・相続期限・墓じまいの損益分岐点を試算・比較できるサイトです。

## データ収録範囲・適用基準
- 解体単価・修繕指数収録期間: ${siteMeta.date_from} 〜 ${siteMeta.date_to}（${siteMeta.total_points}期分）
- 最新全国平均（${latest.date}）: 木造解体 ${latest.national.wood_man_per_tsubo.toFixed(2)}万円/坪 / 鉄骨造解体 ${latest.national.steel_man_per_tsubo.toFixed(2)}万円/坪 / RC造解体 ${latest.national.rc_man_per_tsubo.toFixed(2)}万円/坪 / 全国空き家率 ${latest.national.akiya_rate_pct}%（放置型空き家 ${latest.national.other_akiya_rate_pct}%）
- 適用法改正・税制基準: 2023年12月施行「管理不全空き家等の住宅用地特例解除（実質約4.2倍・東京23区は約3.9倍・計算上最大6倍）」、2024年1月改正「空き家3,000万円特別控除（買主側での翌年2月15日までの解体・耐震改修対応）」、2024年4月施行「相続登記義務化（10万円以下の過料・過去相続分は2027年3月31日期限）」、2026年4月施行「住所変更登記義務化（5万円以下の過料）」
- 令和9年度（2027年度）税制改正大綱サマリー（${reform2027?.cabinet_decision_date ?? reform2027?.announced_date ?? "2026-12-25"}閣議決定・法案成立後に確定）:
  - 空き家特例: ${reform2027?.akiya_special_deduction?.summary ?? ""}
  - 相続登記の登録免許税: ${reform2027?.inheritance_registration_tax?.summary ?? ""}
- 出典: ${siteMeta.source_credit}

## 主要ページ・インタラクティブ試算ツール
- トップ（全国空き家率・解体単価＆総合試算表）: ${baseUrl}/
- 実家の手残り試算（空き家維持 vs 更地解体売却 vs そのまま売却・買取、譲渡税・3,000万円控除・きょうだい分配対応）: ${baseUrl}/tools/disposal-simulator/
- 空き家の固定資産税（住宅用地特例解除）＆相続登記費用シミュレーター: ${baseUrl}/tools/akiya-tax/
- 相続手続き期限＆空き家3,000万円特別控除 逆算カレンダー: ${baseUrl}/tools/inheritance-deadline/
- 遠方の墓維持 vs 墓じまい（永代供養・樹木葬）15年損益＆葬祭費シミュレーター: ${baseUrl}/tools/hakajimai-simulator/
- 売れない実家・土地の最終出口（相続土地国庫帰属制度・法定負担金 vs 維持・買取・相続放棄）シミュレーター: ${baseUrl}/tools/kokko-kizoku/
- 主要${siteMeta.total_cases}パターン 実家・空き家・お墓タイプ別相場データベース: ${baseUrl}/cases/
- 実家・終活の2択損益分岐比較一覧（${siteMeta.total_compare_pairs}組）: ${baseUrl}/compare/
- 全国47都道府県別 空き家率・解体坪単価・代表自治体解体補助金一覧: ${baseUrl}/pref/
- 年別 解体工事単価・維持修繕指数アーカイブ: ${baseUrl}/history/
- 解説ガイド一覧: ${baseUrl}/guide/
- RSSフィード: ${baseUrl}/rss.xml
- サイトマップ: ${baseUrl}/sitemap.xml

## 解説ガイド（恒久URL）
- 実家の更地売却 vs 古家付き・そのまま買取の損益分岐: ${baseUrl}/guide/sarachi-vs-furuya-breakeven/
- 空き家の固定資産税（最大6倍・実質約4.2倍）と管理不全空き家対策: ${baseUrl}/guide/akiya-6x-tax-reform/
- 相続登記の義務化（2027年3月末猶予期限）と空き家3,000万円特別控除: ${baseUrl}/guide/sozoku-toki-penalty-3000man/
- 解体工事の坪単価（木造・鉄骨・RC）とアスベスト調査・残置物費用: ${baseUrl}/guide/kaitai-cost-asbestos/
- 実家の片付け・遺品整理の費用相場と解体前に損しない進め方: ${baseUrl}/guide/jikka-kataduke-ihin-cost/
- 空き家解体補助金の調べ方・着工前申請スケジュールと注意点: ${baseUrl}/guide/kaitai-subsidy-guide/
- 相続土地国庫帰属制度の費用・審査要件と不承認事例: ${baseUrl}/guide/kokko-kizoku-cost-guide/
- 墓じまい費用相場と遠方のお墓維持15年回収年数: ${baseUrl}/guide/hakajimai-cost-15year-payback/

## 全国47都道府県別 解体相場・解体補助金ページ
${prefLines}

## 代表ケース別ページ（全カテゴリ抜粋）
${topCases}

## 2択損益分岐比較ページ（全カテゴリ抜粋）
${topPairs}
`;

  return new Response(body, {
    headers: { "Content-Type": "text/plain; charset=utf-8" },
  });
};
