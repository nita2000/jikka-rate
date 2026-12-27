export interface OfficialSource {
  id: string;
  org: string;
  title: string;
  url: string;
  note?: string;
}

export interface FaqItem {
  q: string;
  a: string;
}

export const OFFICIAL_SOURCES: Record<string, OfficialSource> = {
  stat_jyutaku: {
    id: "stat_jyutaku",
    org: "総務省統計局",
    title: "住宅・土地統計調査",
    url: "https://www.stat.go.jp/data/jyutaku/index.htm",
    note: "都道府県別の総空き家率・放置型空き家率の基礎統計",
  },
  stat_kouri: {
    id: "stat_kouri",
    org: "総務省統計局",
    title: "小売物価統計調査",
    url: "https://www.stat.go.jp/data/kouri/",
    note: "工事修繕・維持管理コスト等の物価動向指標",
  },
  mlit_akiya: {
    id: "mlit_akiya",
    org: "国土交通省",
    title: "空家等対策の推進に関する特別措置法関連情報",
    url: "https://www.mlit.go.jp/jutakukentiku/house/jutakukentiku_house_tk3_000035.html",
    note: "管理不全空き家・特定空き家の指導・勧告および空き家対策制度の公式基準",
  },
  mlit_chika: {
    id: "mlit_chika",
    org: "国土交通省",
    title: "都道府県地価調査",
    url: "https://www.mlit.go.jp/totikensangyo/totikensangyo_fr4_000044.html",
    note: "都道府県別の住宅地地価水準",
  },
  nta_3306: {
    id: "nta_3306",
    org: "国税庁",
    title: "タックスアンサー No.3306 被相続人の居住用財産（空き家）を売ったときの特例",
    url: "https://www.nta.go.jp/taxes/shiraberu/taxanswer/joto/3306.htm",
    note: "空き家3,000万円特別控除・買主解体要件・期限および相続人3人以上2,000万円上限の公式要件",
  },
  moj_sozoku: {
    id: "moj_sozoku",
    org: "法務省",
    title: "不動産を相続した方へ（相続登記・遺産分割）",
    url: "https://www.moj.go.jp/MINJI/minji05_00435.html",
    note: "相続登記の申請義務化（3年以内・過料10万円以下）と2027年3月末猶予期限",
  },
  moj_kokko: {
    id: "moj_kokko",
    org: "法務省",
    title: "相続土地国庫帰属制度の概要",
    url: "https://www.moj.go.jp/MINJI/minji05_00457.html",
    note: "審査手数料・負担金算定式・却下・不承認要件および運用実績",
  },
  moj_fudosan_law: {
    id: "moj_fudosan_law",
    org: "法務省",
    title: "所有者不明土地の解消に向けた民事基本法制の見直し（相続登記・住所変更登記の義務化）",
    url: "https://www.moj.go.jp/MINJI/minji05_00343.html",
    note: "相続登記義務化・住所変更登記義務化・相続土地国庫帰属法の基本法制",
  },
  mhlw_eisei: {
    id: "mhlw_eisei",
    org: "厚生労働省",
    title: "衛生行政報告例（改葬件数等）",
    url: "https://www.mhlw.go.jp/toukei/list/36-19.html",
    note: "全国の埋葬・火葬・改葬（墓じまい）件数統計",
  },
  mhlw_asbestos: {
    id: "mhlw_asbestos",
    org: "厚生労働省",
    title: "石綿総合情報ポータルサイト（解体・改修時の事前調査）",
    url: "https://www.ishiwata.mhlw.go.jp/",
    note: "解体工事前の有資格者による石綿事前調査・報告義務の公式案内",
  },
  mof_tax_reform: {
    id: "mof_tax_reform",
    org: "財務省",
    title: "税制改正の概要（令和9年度税制改正要望・大綱関連資料）",
    url: "https://www.mof.go.jp/tax_policy/tax_reform/outline/index.html",
    note: "空き家特例・登録免許税等の年度別税制改正資料",
  },
  kokusen_ihin: {
    id: "kokusen_ihin",
    org: "国民生活センター",
    title: "遺品整理サービスでの契約トラブルについての注意喚起（2018年7月19日公表）",
    url: "https://www.kokusen.go.jp/news/data/n-20180719_1.html",
    note: "高額な追加請求・遺品の誤処分・キャンセル料トラブル事例と確認ポイント",
  },
};

export function getOfficialSources(ids: string[]): OfficialSource[] {
  return ids
    .map((id) => OFFICIAL_SOURCES[id])
    .filter((item): item is OfficialSource => Boolean(item));
}

export function buildFaqSchema(items: FaqItem[]) {
  return {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: items.map((item) => ({
      "@type": "Question",
      name: item.q,
      acceptedAnswer: {
        "@type": "Answer",
        text: item.a,
      },
    })),
  };
}
