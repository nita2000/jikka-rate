import type { APIRoute } from "astro";
import siteMeta from "../data/meta.json";
import propertyCases from "../data/property_cases.json";
import comparePairs from "../data/compare_pairs.json";
import prefectures from "../data/prefectures.json";
import historyYearly from "../data/history_yearly.json";

function latestIsoDate(a: string, b: string): string {
  return a >= b ? a : b;
}

export const GET: APIRoute = ({ site }) => {
  const baseUrl = (site ?? new URL("https://jikka-shisan.com")).toString().replace(/\/$/, "");
  const dataLastmod = siteMeta.date_to;
  const contentUpdatedAt = latestIsoDate(dataLastmod, "2026-12-05");

  const updatedStaticPaths = new Set([
    "/",
    "/tools/disposal-simulator/",
    "/tools/akiya-tax/",
    "/tools/inheritance-deadline/",
    "/tools/hakajimai-simulator/",
    "/tools/kokko-kizoku/",
    "/guide/",
    "/guide/akiya-6x-tax-reform/",
    "/guide/sarachi-vs-furuya-breakeven/",
    "/guide/sozoku-toki-penalty-3000man/",
    "/guide/kaitai-cost-asbestos/",
    "/guide/jikka-kataduke-ihin-cost/",
    "/guide/kaitai-subsidy-guide/",
    "/guide/kokko-kizoku-cost-guide/",
    "/guide/hakajimai-cost-15year-payback/",
    "/about/",
  ]);

  const staticEntries = [
    "/",
    "/tools/disposal-simulator/",
    "/tools/akiya-tax/",
    "/tools/inheritance-deadline/",
    "/tools/hakajimai-simulator/",
    "/tools/kokko-kizoku/",
    "/cases/",
    "/compare/",
    "/pref/",
    "/history/",
    "/guide/",
    "/guide/akiya-6x-tax-reform/",
    "/guide/sarachi-vs-furuya-breakeven/",
    "/guide/sozoku-toki-penalty-3000man/",
    "/guide/kaitai-cost-asbestos/",
    "/guide/jikka-kataduke-ihin-cost/",
    "/guide/kaitai-subsidy-guide/",
    "/guide/kokko-kizoku-cost-guide/",
    "/guide/hakajimai-cost-15year-payback/",
    "/about/",
    "/privacy/",
  ].map((path) => ({
    path,
    lastmod: updatedStaticPaths.has(path) ? contentUpdatedAt : dataLastmod,
  }));

  const dynamicEntries = [
    ...propertyCases.map((c) => ({ path: `/cases/${c.slug}/`, lastmod: contentUpdatedAt })),
    ...comparePairs.map((p) => ({ path: `/compare/${p.slug}/`, lastmod: contentUpdatedAt })),
    ...prefectures.map((p) => ({ path: `/pref/${p.slug}/`, lastmod: dataLastmod })),
    ...historyYearly.map((y) => ({ path: `/history/${y.year}/`, lastmod: dataLastmod })),
  ];

  const urls = [...staticEntries, ...dynamicEntries]
    .map(
      (entry) => `  <url>
    <loc>${baseUrl}${entry.path}</loc>
    <lastmod>${entry.lastmod}</lastmod>
  </url>`,
    )
    .join("\n");

  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${urls}
</urlset>
`;

  return new Response(xml, {
    headers: { "Content-Type": "application/xml; charset=utf-8" },
  });
};
