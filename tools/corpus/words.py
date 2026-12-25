"""Made-up business content in Japanese and English. All companies, people and figures are invented."""
import datetime
import random

COMPANIES = {
    "ja": ["株式会社みなと商事", "東雲システムズ株式会社", "あおば精機株式会社", "有限会社北山製作所", "株式会社サンライズ・ロジスティクス", "一般社団法人まちづくり協議会"],
    "en": ["Harbor Trading Co., Ltd.", "Shinonome Systems Inc.", "Aoba Precision Ltd.", "Kitayama Works LLC", "Sunrise Logistics Corp.", "Town Planning Council"],
}
PEOPLE = {
    "ja": ["山田 太郎", "佐藤 花子", "鈴木 一郎", "高橋 美咲", "田中 健", "伊藤 直子", "渡辺 誠", "中村 由美", "小林 大輔", "加藤 恵"],
    "en": ["Alex Morgan", "Jamie Lee", "Sam Carter", "Taylor Brooks", "Chris Nolan", "Robin Hayes", "Jordan Blake", "Casey Reed", "Drew Ellis", "Pat Quinn"],
}
DEPARTMENTS = {
    "ja": ["営業部", "開発部", "総務部", "経理部", "品質保証部", "物流部"],
    "en": ["Sales", "Development", "General Affairs", "Accounting", "Quality", "Logistics"],
}
PRODUCTS = {
    "ja": ["ノートパソコン 14型 (Core i7 / 16GB)", "液晶モニター 27インチ", "無線LANアクセスポイント", "クラウド利用料（年間）", "導入支援作業", "保守サポート（平日9時〜17時）",
           "A4コピー用紙 5,000枚", "トナーカートリッジ BK", "会議用テーブル W1800", "オフィスチェア", "サーバーラック 42U", "UPS 1500VA"],
    "en": ['Laptop 14" (Core i7 / 16GB)', '27" monitor', "Wireless access point", "Cloud subscription (1 year)", "Implementation services", "Support, weekdays 9:00-17:00",
           "A4 copy paper, 5,000 sheets", "Toner cartridge BK", "Meeting table W1800", "Office chair", "Server rack 42U", "UPS 1500VA"],
}
TASKS = {
    "ja": ["要件定義", "基本設計", "詳細設計", "開発", "単体テスト", "結合テスト", "総合テスト", "データ移行", "利用者教育", "本番切替", "初期サポート", "振り返り"],
    "en": ["Requirements", "Basic design", "Detailed design", "Development", "Unit test", "Integration test", "System test", "Data migration", "User training", "Go-live", "Early support", "Review"],
}
POINTS = {
    "ja": ["受注から出荷までの日数を平均5.2日から3.0日に短縮します。", "紙の申請書をすべて電子化し、承認の停滞を見えるようにします。", "拠点ごとに異なる商品コードを統一し、二重登録をなくします。",
           "既存の会計システムとは夜間にデータを連携します（1日1回）。", "個人情報は国内のデータセンターで暗号化して保管します。", "障害が起きたときは30分以内に一次連絡を行います。",
           "導入費用は約2年3か月で回収できる見込みです。", "現場の担当者が使い続けられる、操作の少ない画面を重視します。"],
    "en": ["Cut the time from order to shipment from 5.2 to 3.0 days on average.", "Replace paper forms with electronic ones and show where approvals are stuck.",
           "Use one product code for all sites and stop double entry.", "Exchange data with the existing accounting system every night.",
           "Store personal data encrypted in a domestic data center.", "Give a first response within 30 minutes of an outage.",
           "Recover the cost of the project in about 2 years and 3 months.", "Keep screens simple so that staff on site go on using them."],
}
PARAGRAPHS = {
    "ja": ["本報告書は、2025年度上期における営業活動の結果と、下期に向けた課題をまとめたものである。売上高は前年同期比で8.4％増加し、計画を上回った。一方で、原材料価格の上昇により営業利益率は0.6ポイント低下しており、価格改定と生産性の向上を並行して進める必要がある。",
           "調査は、2025年7月1日から8月31日までの2か月間に、国内12拠点の担当者248名を対象として実施した。回答率は91.5％（227名）であった。設問は選択式を中心とし、「業務で困っていること」については自由記述を併用した。",
           "新しい物流システム（WMS）の導入により、棚卸に要する時間は1拠点あたり約6時間短縮された。ただし、ハンディ端末の操作に慣れるまでに2〜3週間を要したことから、次の拠点では事前研修の期間を長めに確保することが望ましい。",
           "なお、本文中の数値は速報値であり、確定値は翌月15日までに経理部から通知する。グラフおよび表は、特に断りのない限り百万円単位（単位未満切捨て）で表示している。",
           "以上の結果から、当社が優先して取り組むべき事項は、(1)受注業務の標準化、(2)在庫データの即時更新、(3)問い合わせ窓口の一本化、の3点であると考える。それぞれの実施時期と担当部署は、第4章で述べる。"],
    "en": ["This report sums up the sales activities of the first half of fiscal 2025 and the issues that remain for the second half. Revenue grew by 8.4% over the same period of last year and exceeded the plan. Operating margin, however, fell by 0.6 points because of higher material costs, so price revisions and productivity work have to go ahead side by side.",
           "The survey ran for two months, from July 1 to August 31, 2025, and covered 248 staff members at 12 sites. The response rate was 91.5% (227 people). Most questions were multiple choice; an open question asked about difficulties in daily work.",
           "The new warehouse management system shortened stocktaking by about six hours per site. Since it took two to three weeks to get used to the handheld terminals, the next sites should plan a longer training period before the switch.",
           "The figures in the text are preliminary. Accounting will announce the final figures by the 15th of the following month. Unless noted otherwise, charts and tables are in millions of yen, rounded down.",
           "We therefore see three priorities: (1) standard order processing, (2) immediate stock updates and (3) a single point of contact for inquiries. Chapter 4 describes schedules and responsibilities."],
}
MONTHS = {"ja": ["4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月", "1月", "2月", "3月"],
          "en": ["Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec", "Jan", "Feb", "Mar"]}
REGIONS = {"ja": ["北海道", "東北", "関東", "中部", "近畿", "中国・四国", "九州"], "en": ["Hokkaido", "Tohoku", "Kanto", "Chubu", "Kinki", "Chugoku/Shikoku", "Kyushu"]}


class Words:
    """Content in one language, the same for the same seed."""

    def __init__(self, lang, seed):
        self.lang, self.r = lang, random.Random("%s-%s" % (lang, seed))
        self.ja = lang == "ja"
        self.company, self.client = self.r.sample(COMPANIES[lang], 2)
        self.people = self.r.sample(PEOPLE[lang], len(PEOPLE[lang]))
        self.date = datetime.date(2025, 1, 6) + datetime.timedelta(days=self.r.randrange(0, 330))

    def t(self, ja, en):
        return ja if self.ja else en

    def pick(self, table, n):
        return self.r.sample(table[self.lang], min(n, len(table[self.lang])))

    def all(self, table):
        return table[self.lang]

    def day(self, plus=0):
        d = self.date + datetime.timedelta(days=plus)
        return "%d年%d月%d日" % (d.year, d.month, d.day) if self.ja else d.strftime("%B ") + "%d, %d" % (d.day, d.year)

    def series(self, n, low, high):
        v, out = self.r.uniform(low, high), []
        for _ in range(n):
            v = min(high, max(low, v + self.r.uniform(-0.18, 0.2) * (high - low)))
            out.append(round(v, 1))
        return out

    def yen(self, n):
        return "¥{:,}".format(n)
