/**
 * アフィリエイト（収益化）リンクの一元管理モジュール。
 * A8.net等の規約に完全準拠（コード改変禁止・1pxインプレッション計測画像出力・GA4クリック計測対応）。
 * ASP提携後、各枠にクリックURL（url）と計測用1px画像URL（impPixel）を設定するだけで、
 * 全ページのCTAおよびシミュレーター結果連動型の動的CTAへ一斉反映されます。
 */
export type AffiliateSlot = "akiya" | "akiya_house" | "shakuchi" | "sell" | "kaitai" | "ihin" | "kuyo" | "sozoku";

export interface AffiliateSecondaryEntry {
  url: string;
  impPixel: string;
  providerLabel: string;
  analyticsLabel?: string;
  buttonText: string;
  useAttributionSrc?: boolean;
  /** 自由テキスト素材のみ true（外部遷移アイコンを付加可。通常テキスト素材は1文字も改変せず false） */
  isFreeText?: boolean;
}

export interface AffiliateEntry {
  url: string;
  impPixel: string;
  providerLabel: string;
  analyticsLabel?: string;
  buttonText: string;
  microCopy: string;
  disclaimer: string;
  useAttributionSrc?: boolean;
  isFreeText?: boolean;
  /** 同枠内で比較提示する第2選択肢 */
  secondary?: AffiliateSecondaryEntry;
}

export const AFFILIATE_LINKS: Record<AffiliateSlot, AffiliateEntry> = {
  /** 1. 訳あり物件専門買取（訳アリ不動産買取専門店【ラクウル】） */
  akiya: {
    url: "https://px.a8.net/svt/ejp?a8mat=4BGS18+3F8X6A+56AO+5YJRM",
    impPixel: "https://www16.a8.net/0.gif?a8mat=4BGS18+3F8X6A+56AO+5YJRM",
    providerLabel: "訳あり物件専門買取（ラクウル）",
    buttonText: "訳あり物件の専門店【ラクウル】",
    microCopy: "解体や片付けを始める前の段階で、現状のままの買取目安を確認できます。",
    disclaimer:
      "※実際の買取額は立地・接道条件・残置物や建物の状態により異なります。解体を発注する前の判断材料としてご活用ください。",
  },
  /** 1-b. 空き家・中古戸建て専門買取（空き家・中古戸建ての買取専門【ラクウル】） */
  akiya_house: {
    url: "https://px.a8.net/svt/ejp?a8mat=4BGS18+42GTRM+56AO+HV7V6",
    impPixel: "https://www15.a8.net/0.gif?a8mat=4BGS18+42GTRM+56AO+HV7V6",
    providerLabel: "空き家・中古戸建て専門買取（ラクウル）",
    buttonText: "空き家・中古戸建ての買取専門【ラクウル】",
    microCopy: "解体費や片付け費用をかける前に、空き家そのままの買取目安を確認できます。",
    disclaimer:
      "※実際の買取額は立地・築年数・敷地条件や残置物の量により異なります。解体を発注する前の判断材料としてご活用ください。",
  },
  /** 1-c. 借地権専門相談・買取（借地権 無料相談ドットコム） */
  shakuchi: {
    url: "https://px.a8.net/svt/ejp?a8mat=4BGS18+4MPKC2+5TEW+5YJRM",
    impPixel: "https://www14.a8.net/0.gif?a8mat=4BGS18+4MPKC2+5TEW+5YJRM",
    providerLabel: "借地権の売却・買取相談（借地権 無料相談ドットコム）",
    buttonText: "相談からワンストップで対応【借地権 無料相談ドットコム】",
    microCopy: "地主への承諾交渉や解体返還が必要になる前に、借地権付き建物のまま手放せるか相談できます。",
    disclaimer:
      "※借地権の評価や譲渡承諾料は契約内容・残存期間・地主との交渉条件により異なります。自費解体して更地返還する前に専門窓口へ確認するのが安全です。",
  },
  /** 2. 実家・相続不動産の売却相談（メイン：ざっくりAI査定＋／サブ：相続の窓口、ともにA8.net通常テキスト素材・文言改変不可） */
  sell: {
    url: "https://px.a8.net/svt/ejp?a8mat=4BGS18+3RR0VM+5Y9M+5YJRM",
    impPixel: "https://www13.a8.net/0.gif?a8mat=4BGS18+3RR0VM+5Y9M+5YJRM",
    providerLabel: "不動産AI査定・相続売却相談（ざっくりAI査定＋／相続の窓口）",
    analyticsLabel: "ざっくりAI査定＋",
    buttonText: "電話ラッシュなし！AI査定×買取相談のワンストップ不動産サービス【ざっくりAI査定＋】",
    microCopy: "売却を決める前の段階でも、電話連絡を気にせず概算相場や手続きの段取りを確認できます。",
    disclaimer:
      "※同じ都道府県内でも、前面道路の幅員・再建築の可否・近隣の成約事例により実勢価格は大きく変わります。解体や片付けの前に実額を確認しておくのが安全です。",
    secondary: {
      url: "https://px.a8.net/svt/ejp?a8mat=4BGS18+3PDAGI+56AO+BWVTE",
      impPixel: "https://www11.a8.net/0.gif?a8mat=4BGS18+3PDAGI+56AO+BWVTE",
      providerLabel: "相続不動産の売却相談（相続の窓口）",
      analyticsLabel: "相続の窓口",
      buttonText: "相続の面倒ごとをワンストップで解決【相続の窓口】",
    },
  },
  /** 3. 解体工事・空き家撤去一括見積もり（メイン：解体工事比較ナビ［もしも・自由テキスト］／サブ：解体工事110番［A8.net通常テキスト・文言改変不可］） */
  kaitai: {
    url: "//af.moshimo.com/af/c/click?a_id=5918326&p_id=7492&pc_id=21642&pl_id=93938",
    impPixel: "//i.moshimo.com/af/i/impression?a_id=5918326&p_id=7492&pc_id=21642&pl_id=93938",
    providerLabel: "解体工事の見積もり比較・業者紹介（解体工事比較ナビ／解体工事110番）",
    analyticsLabel: "解体工事比較ナビ（7492）",
    buttonText: "解体工事比較ナビで複数社の見積もりを比べる",
    isFreeText: true,
    microCopy: "明細の内訳を比較することで、外構撤去やアスベスト調査費の過不足を確認しやすくなります。",
    disclaimer:
      "※解体工事費は前面道路の幅員・地中埋設物・アスベスト事前調査の結果により変動します。着工前の自治体補助金とあわせて確認してください。",
    useAttributionSrc: true,
    secondary: {
      url: "https://px.a8.net/svt/ejp?a8mat=4BGWQE+BOXNN6+39GM+1ZI5R6",
      impPixel: "https://www19.a8.net/0.gif?a8mat=4BGWQE+BOXNN6+39GM+1ZI5R6",
      providerLabel: "解体工事・空き家撤去の無料見積もり（解体工事110番）",
      analyticsLabel: "解体工事110番",
      buttonText: "【解体工事110番】最適な解体業者を紹介できます",
    },
  },
  /** 3-b. 遺品整理・空き家片付け一括見積もり（ぽいみつ：afb PID:16602 自由テキスト素材 ID:531575） */
  ihin: {
    url: "https://t.afi-b.com/visit.php?a=m16602I-K531575l&p=z10032105",
    impPixel: "https://t.afi-b.com/lead/m16602I/z10032105/K531575l",
    providerLabel: "遺品整理・空き家片付け見積もり（ぽいみつ）",
    analyticsLabel: "ぽいみつ（16602）",
    buttonText: "遺品整理・空き家片付けの見積もりを比較する",
    isFreeText: true,
    microCopy: "「ぽいみつ」は遺品整理・不用品回収・空き家清掃の無料見積もり比較サービスです。解体業者へ残置物を丸投げする前に費用目安を確認できます。",
    disclaimer:
      "※実際の片付け・遺品整理費用は荷物の量・搬出階数・車両手配・地域条件により異なります。解体工事の付帯処分費と並べて比較してください。",
  },
  /** 4. 墓じまい代行・相見積もり相談（墓じまいパートナーズ） */
  kuyo: {
    url: "//af.moshimo.com/af/c/click?a_id=5918327&p_id=7496&pc_id=21651&pl_id=93975",
    impPixel: "//i.moshimo.com/af/i/impression?a_id=5918327&p_id=7496&pc_id=21651&pl_id=93975",
    providerLabel: "墓じまい代行・相見積もり相談（墓じまいパートナーズ）",
    buttonText: "墓じまいの費用目安・代行手順を相談する",
    isFreeText: true,
    microCopy: "離檀の段取り・行政手続き・石材撤去の見積もりまで、家族会議の前に全体費用を確認できます。",
    disclaimer:
      "※実際の墓じまい費用は区画の広さ・搬出経路・寺院や霊園の規約により異なります。撤去工事の前に全体の費用と手順を確認しておくと安心です。",
    useAttributionSrc: true,
  },
  /** 5. 相続登記・名義変更・相続手続き相談（メイン：司法書士 nocos［A8.net 固定テキスト］／サブ：税理士ドットコム［afb PID:8833 相続専用LP ID:299854 固定テキスト］） */
  sozoku: {
    url: "https://px.a8.net/svt/ejp?a8mat=4BGS18+3SXW36+5N2A+5YZ76",
    impPixel: "https://www14.a8.net/0.gif?a8mat=4BGS18+3SXW36+5N2A+5YZ76",
    providerLabel: "相続手続き・税理士相談（nocos／税理士ドットコム）",
    analyticsLabel: "nocos（相続登記）",
    buttonText: "相続専門の司法書士が100名以上！【nocos-ノコス】",
    microCopy: "不動産の名義変更・戸籍収集は司法書士、相続税申告の試算・依頼は税理士へそれぞれ無料で相談できます。",
    disclaimer:
      "※相続登記や相続税申告に必要な書類・報酬は、相続人の人数・財産の評価額・未登記の有無により異なります。",
    secondary: {
      url: "https://t.afi-b.com/visit.php?a=Z8833e-a299854H&p=z10032105",
      impPixel: "https://t.afi-b.com/lead/Z8833e/z10032105/a299854H",
      providerLabel: "相続税申告の税理士紹介（税理士ドットコム）",
      analyticsLabel: "税理士ドットコム（相続）",
      buttonText: "相続税申告での信頼できる税理士選び",
    },
  },
};

export function getAffiliate(slot: AffiliateSlot): AffiliateEntry {
  return AFFILIATE_LINKS[slot];
}
