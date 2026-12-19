"""Hand-written Japanese -> English names. Unknown values pass through unchanged."""


def _pairs(text):
    return dict(p.strip().split("=") for p in text.split(";") if p.strip())


SKILLS = _pairs("""
探索=Search; 視認=Recognition; 開錠=Unlock; 財宝鑑定=Appraisal; 考古学=Archaeology; 宗教学=Theology;
生物学=Biology; 生態調査=Ecological Research; 美術=Art; 天文学=Astronomy; 地理学=Geography; 釣り=Fishing;
採集=Gathering; 調達=Procurement; サルベージ=Salvage; 調理=Cooking; 工芸=Handicrafts; 保管=Storage;
社交=Sociability; 会計=Accounting; 鋳造=Casting; 縫製=Sewing; 錬金術=Alchemy; 運用=Operation;
操帆=Sail Handling; 漕船=Rowing; 修理=Repair; 見張り=Lookout; 砲術=Gunnery; 弾道学=Ballistics;
水平射撃=Horizontal Fire; 貫通=Penetration; 剣術=Swordplay; 応用剣術=Advanced Swordplay; 狙撃術=Sniping;
突撃=Charge; 投てき術=Throwing; 罠=Trap; 行軍=March; 戦術=Tactics; 統率=Leadership; 回避=Evasion;
生存=Survival; 警戒=Vigilance; 収奪=Plunder; 調教=Training; 外科医術=Surgery; 応急処置=First Aid;
宝石取引=Gem Trading; 酒類取引=Liquor Trading; 工芸品取引=Handicraft Trading; 貴金属取引=Precious Metal Trading;
医薬品取引=Medicine Trading; 嗜好品取引=Luxury Trading; 家畜取引=Livestock Trading; 香辛料取引=Spice Trading;
商品知識=Goods Knowledge; 航行技術=Navigation Technique; 管理技術=Management Technique; 兵器技術=Weapons Technique;
英語=English; ドイツ語=German; フランス語=French; オランダ語=Dutch; スペイン語=Spanish; ポルトガル語=Portuguese;
イタリア語=Italian; ラテン語=Latin; ギリシャ語=Greek; ヘブライ語=Hebrew; アラビア語=Arabic; トルコ語=Turkish;
ペルシャ語=Persian; ノルド語=Norse; ケルト語=Celtic; スラブ諸語=Slavic Languages; 古代エジプト語=Ancient Egyptian;
スワヒリ語=Swahili; 西アフリカ諸語=West African Languages; インド諸語=Indian Languages; 中国語=Chinese;
日本語=Japanese; 朝鮮語=Korean; タイ・ビルマ語=Thai-Burmese; モン・クメール諸語=Mon-Khmer Languages;
マラユ・タガログ語=Malay-Tagalog; オセアニア諸語=Oceanian Languages; 北米諸語=North American Languages;
極北諸語=Arctic Languages; マヤ諸語=Mayan Languages; ナワトル語=Nahuatl; ケチュア語=Quechua
""")

# Every town in towns.csv; quest offer cities are a subset.
CITIES = _pairs("""
サンフランシスコ=San Francisco; タコマ=Tacoma; シトカ=Sitka; サクラメント=Sacramento; バロー=Barrow;
チャーチル=Churchill; グレートプレーンズ=Great Plains; ボストン=Boston; オマハ=Omaha;
長崎=Nagasaki; 澳門=Macau; 泉州=Quanzhou; 安平=Anping; 淡水=Tamsui; 杭州=Hangzhou; 重慶=Chongqing;
雲台山=Mount Yuntai; 漢陽=Hanyang; 釜山=Busan; 浦項=Pohang; 堺=Sakai; 江戸=Edo; ザナドゥ=Xanadu; 西安=Xian;
サマルカンド=Samarkand;
ナント=Nantes; カレー=Calais; アントワープ=Antwerp; ロンドン=London; ドーバー=Dover; プリマス=Plymouth;
ボルドー=Bordeaux; ストックホルム=Stockholm; ヘルデル=Den Helder; オスロ=Oslo; アムステルダム=Amsterdam;
ハンブルク=Hamburg; エディンバラ=Edinburgh; コペンハーゲン=Copenhagen; ダブリン=Dublin; リューベック=Lubeck;
リガ=Riga; ベルゲン=Bergen; フローニンゲン=Groningen; ダンツィヒ=Danzig; ブレーメン=Bremen; ヴィスビー=Visby;
オクスフォード=Oxford; フランクフルト=Frankfurt; コッコラ=Kokkola; サンクトペテルブルク=Saint Petersburg;
マンチェスター=Manchester; ルアーブル=Le Havre; ロッテルダム=Rotterdam; ポーツマス=Portsmouth; ヨーテボリ=Gothenburg;
オポルト=Porto; リスボン=Lisbon; ファロ=Faro; セビリア=Seville; マラガ=Malaga; バレンシア=Valencia; パルマ=Palma;
バルセロナ=Barcelona; モンペリエ=Montpellier; マルセイユ=Marseille; ジェノヴァ=Genoa; カルヴィ=Calvi;
サッサリ=Sassari; カリアリ=Cagliari; ピサ=Pisa; セウタ=Ceuta; カサブランカ=Casablanca; マディラ=Madeira;
ラスパルマス=Las Palmas; ヒホン=Gijon; チュニス=Tunis; アルジェ=Algiers; トリポリ=Tripoli; アゾレス=Azores;
パリ=Paris; フィレンツェ=Florence; ビルバオ=Bilbao; ヴィアナドカステロ=Viana do Castelo; サグレス=Sagres;
アテネ=Athens; ラグーザ=Ragusa; ヴェネツィア=Venice; ナポリ=Naples; シラクサ=Syracuse; アレクサンドリア=Alexandria;
ヤッファ=Jaffa; ベイルート=Beirut; ファマガスタ=Famagusta; カイロ=Cairo; トリエステ=Trieste; アンコナ=Ancona;
ザダール=Zadar; イスタンブール=Istanbul; カンディア=Candia; サロニカ=Salonika; カッファ=Caffa; トレビゾント=Trebizond;
オデッサ=Odessa; ベンガジ=Benghazi; セヴァストポリ=Sevastopol; ローマ=Rome; カッターロ=Cattaro;
サントメ=Sao Tome; アルギン=Arguin; シエラレオネ=Sierra Leone; カーボヴェルデ=Cape Verde; アビジャン=Abidjan;
サンジョルジュ=Sao Jorge; ルアンダ=Luanda; ベニン=Benin; ドゥアラ=Douala; ガボン=Gabon;
ケープ=Cape Town; カリビブ=Karibib; モザンビーク=Mozambique; ソファラ=Sofala; タマタブ=Tamatave; ベンゲラ=Benguela;
ナタール=Natal; イニャンバネ=Inhambane;
ザンジバル=Zanzibar; モガディシオ=Mogadishu; マスカット=Muscat; ホルムズ=Hormuz; ディヴ=Diu; アデン=Aden;
カリカット=Calicut; ゴア=Goa; バスラ=Basra; モンバサ=Mombasa; マッサワ=Massawa; スエズ=Suez; コチン=Cochin;
セイロン=Ceylon; ポンディシェリ=Pondicherry; マスリパタム=Masulipatam; カルカッタ=Calcutta; キルワ=Kilwa;
ソコトラ=Socotra; ジェッダ=Jeddah; マリンディ=Malindi; セイラ=Zeila; ジョファール=Dhofar; マンガロール=Mangalore;
ヴィシャーカパトナム=Visakhapatnam; マナーマ=Manama; ヤンブー=Yanbu;
パレンバン=Palembang; マラッカ=Malacca; パタニ=Pattani; ヤーデイン=Jiadine; ルン=Run; スラバヤ=Surabaya;
バンジェルマシン=Banjarmasin; マカッサル=Makassar; ジャカルタ=Jakarta; アチン=Aceh; ペグー=Pegu; ロッブリー=Lopburi;
クチン=Kuching; ダバオ=Davao; マニラ=Manila; ブルネイ=Brunei; ディリ=Dili; ジャンビ=Jambi; アンボイナ=Amboina;
テルナーテ=Ternate; ホロ=Jolo; グアム=Guam; サマライ=Samarai;
ジャマイカ=Jamaica; サントドミンゴ=Santo Domingo; サンフアン=San Juan; サンティアゴ=Santiago; ハバナ=Havana;
ポルトベロ=Portobelo; カイエンヌ=Cayenne; ペルナンブコ=Pernambuco; グランドケイマン=Grand Cayman; トルヒーヨ=Trujillo;
メリダ=Merida; ヴェラクルス=Veracruz; マラカイボ=Maracaibo; ウィレムスタッド=Willemstad; カラカス=Caracas;
ナッソー=Nassau; テノチティトラン=Tenochtitlan; アカプルコ=Acapulco; グァテマラ=Guatemala; パナマ=Panama;
トゥンベス=Tumbes; ランバイェケ=Lambayeque; ヒバオア=Hiva Oa; ポートロイヤル=Port Royal;
バイーア=Bahia; リオデジャネイロ=Rio de Janeiro; ブエノスアイレス=Buenos Aires; サンアントニオ=San Antonio;
ウシュアイア=Ushuaia; バルパライソ=Valparaiso; コピアポ=Copiapo; リマ=Lima; クスコ=Cusco; マチュピチュ=Machu Picchu;
カカドゥ=Kakadu; ワンガヌイ=Whanganui; ホバート=Hobart; クガリ=Kugari; ピンジャラ=Pinjarra; ハワイ=Hawaii;
ナルヴィク=Narvik; マンガゼヤ=Mangazeya; ティクシ=Tiksi; ペトロパブロフスク=Petropavlovsk; アクロポリス=Acropolis
""")
# Junk "please delete" rows in towns.csv (no coordinates).
CITIES.update({"削除要請" + ja: "Deletion Request " + en for ja, en in [
    ("", "1"), ("２", "2"), ("３", "3"), ("４", "4"), ("８", "8"), ("９", "9"),
    ("10", "10"), ("11", "11"), ("12", "12"), ("13", "13")]})

OFFERS = _pairs("""
冒険クエスト=Adventure Quest; 交易クエスト=Trade Quest; 海事クエスト=Maritime Quest; 勅命クエスト=Royal Order Quest;
伝承クエスト=Legend Quest; 追究クエスト=Pursuit Quest; 移民誘致クエスト=Immigrant Recruitment Quest;
トレジャーハント=Treasure Hunt; レガシー=Legacy; 収奪・陸戦地図=Plunder/Land Battle Map; 生物学=Biology;
地理学=Geography; 天文学=Astronomy; 宗教学=Theology; 美術=Art; 考古学=Archaeology; 財宝鑑定=Appraisal;
遺跡ダンジョン=Ruins Dungeon; 地図を伴わない天体発見物=Celestial Discovery (No Map);
気象・現象（発見物）=Weather/Phenomenon (Discovery); 沈没船（発見物）=Shipwreck (Discovery);
港・集落（発見物）=Port/Settlement (Discovery); 釣り（発見物）=Fishing (Discovery);
陸地再調査時の報酬=Land Resurvey Reward
""")

ERAS = _pairs("""
神話時代=Age of Myth; 紀元前=BC; 14世紀=14th Century; 19世紀=19th Century
""")
ERAS.update({"%d世紀第%d期" % (c, p): "%dth Century, Period %d" % (c, p)
             for c, last in [(15, 5), (16, 5), (17, 4), (18, 4)] for p in range(1, last + 1)})

CATEGORIES = _pairs("""
史跡=Historic Site; 宗教建築=Religious Architecture; 歴史遺物=Historic Relic; 宗教遺物=Religious Relic;
美術品=Artwork; 財宝=Treasure; 化石=Fossil; 植物=Plant; 虫類=Insect; 鳥類=Bird; 小型生物=Small Creature;
中型生物=Medium Creature; 大型生物=Large Creature; 海洋生物=Marine Life; 港・集落=Port/Settlement;
地理=Geography; 伝承=Legend; 天文=Astronomy; 気象・現象=Weather/Phenomenon; レリック=Relic
""")
