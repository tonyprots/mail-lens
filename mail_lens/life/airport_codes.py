"""Аэропорты регулярных рейсов. Поиск только внутри транспортных полей.

Публичные данные OurAirports (airports.csv, public domain), сокращённая выборка
кодов и городов. https://ourairports.com/data/
Города сопоставлены по названию, стране и координатам с локальной выборкой
GeoNames (https://www.geonames.org/, CC BY 4.0, https://creativecommons.org/licenses/by/4.0/). Для части агломераций
используется город обслуживания. Формат строки — IATA ICAO город.
"""

AIRFIELDS = {}
for _row in """\
AAA NTGA Anaa
AAC HEAR El Arish
AAE DABB Annaba
AAK NGUK Buariki
AAL EKYT Aalborg
AAN OMAL Al Ain
AAP WALS Самаринда
AAQ URKA Анапа
AAR EKAH Aarhus
AAT ZWAT Altay
AAX SBAX Araxá
AAY OYGD Al Ghaydah
AAZ MGQZ Quezaltenango
ABA UNAA Абакан
ABB DNAS Asaba
ABD OIAA Abadan
ABI KABI Abilene
ABJ DIAP Абиджан
ABK HAKD Kebri Dahar
ABL PAFM Ambler
ABM YNPE Bamaga
ABQ KABQ Albuquerque
ABR KABR Aberdeen
ABS HEBL Abu Simbel
ABT OEBA Al-Baha
ABU WATA Atambua
ABV DNAA Абуджа
ABX YMAY East Albury
ABY KABY Albany
ABZ EGPD Aberdeen
ACA MMAA Acapulco
ACC DGAA Аккра
ACE GCRR San Bartolomé
ACF ZWAL Aral
ACH LSZR St. Gallen
ACI EGJA Saint Anne
ACK KACK Nantucket
ACT KACT Waco
ACX ZUYI Xingyi
ACY KACY Atlantic City
ADA LTAF Seyhan
ADB LTBJ Измир
ADD HAAB Аддис-Абеба
ADE OYAA Адан
ADF LTCP Adıyaman
ADJ OJAM Аман
ADK PADK Adak
ADL YPAD Аделаида
ADQ PADQ Kodiak
ADU OITL Ardabil
ADZ SKSP San Andrés
AEB ZGBS Бозе
AEH FTTC Abeche
AEP SABE Буэнос-Айрес
AER URSS Сочи
AES ENAL Ålesund
AET PFAL Allakaket
AEU OIBA Abu Musa
AEX KAEX Alexandria
AEY BIAR Akureyri
AFA SAMR San Rafael
AFL SBAT Alta Floresta
AFZ OIMS Sabzevar
AGA GMAD Агадир
AGE EDWG Wangerooge
AGH ESTA Ängelholm
AGI SMWA Wageningen
AGJ RORA Aguni
AGP LEMG Малага
AGR VIAG Агра
AGS KAGS Augusta
AGT SGES Ciudad del Este
AGU MMAS Агуаскалиентес
AGX VOAT Agatti
AHA VEAP Ambikapur
AHB OEAB Abha
AHE NTHE Ahe Atoll
AHO LIEA Alghero
AIA KAIA Alliance
AIN PAWI Wainwright
AIP VIAX Adampur
AIT NCAI Aitutaki
AJA LFKJ Ajaccio
AJF OESK Al-Jawf
AJI LTCO Ağrı
AJL VELP Aizawl
AJN FMCV Ouani
AJR ESNX Arvidsjaur
AJU SBAR Аракажу
AKA ZLAK Анкан
AKB PAAK Atka
AKF HLKF Kufra
AKI PFAK Akiak
AKJ RJEC Higashikagura
AKK PAKH Akhiok
AKL NZAA Окланд
AKN PAKN King Salmon
AKP PAKP Anaktuvuk Pass
AKR DNAK Акуре
AKS AGGA Auki
AKU ZWAK Aksu
AKV CYKO Akulivik
AKX UATT Актобе
AKY VYSW Sittwe
ALA UAAA Алматы
ALB KALB Albany
ALC LEAL Аликанте
ALF ENAT Alta
ALG DAAG Алжир
ALH YABA Albany
ALO KALO Waterloo
ALP OSAP Алеп
ALS KALS Alamosa
ALW KALW Walla Walla
AMA KAMA Amarillo
AMD VAAH Ахмадабад
AMH HAAM Arba Minch
AMM OJAI Аман
AMQ WAPP Ambon
AMS EHAM Амстердам
AMV ULDD Amderma
ANC PANC Anchorage
ANF SCFA Antofagasta
ANI PANI Aniak
ANR EBAW Антверпен
ANS SPHY Andahuaylas
ANU TAPA Osbourn
ANV PANV Anvik
ANX ENAN Andenes
AOE LTBY Ескишехир
AOG ZYAS Аншан
AOI LIPY Falconara Marittima
AOJ RJSA Aomori
AOO KAOO Altoona
AOR WMKA Alor Satar
APK NTGD Apataki
APL FQNP Нампула
APN KAPN Alpena
APO SKLC Carepa
APW NSFA Апиа
AQA SBAQ Araraquara
AQG ZSAQ Анцин
AQI OEPA Qaisumah
AQJ OJAQ Aqaba
AQP SPQU Арекипа
ARC PARC Arctic Village
ARD WATM Kabola
ARH ULAA Архангельск
ARI SCAR Arica
ARK HTAR Arusha
ARM YARM Armidale
ARN ESSA Стокгольм
ART KART Watertown
ARU SBAU Araçatuba
ARW LRAR Arad
ASB UTAA Ашхабад
ASD MYAF Andros Town
ASE KASE Aspen
ASF URWA Астрахань
ASI FHAW Cat Hill
ASJ RJKA Amami
ASM HHAS Асмара
ASO HASO Asosa
ASP YBAS Alice Springs
ASR LTAU Кайсери
ASU SGAS Асунсион
ASV HKAM Ol Tukai
ASW HESN Асуан
ATC MYCA Arthur's Town
ATH LGAV Афины
ATK PATQ Atqasuk
ATL KATL Atlanta
ATM SBHT Altamira
ATQ VIAR Амритсар
ATT - Atmautluak
ATW KATW Appleton
ATY KATY Watertown
ATZ HEAT Asyut
AUA TNCA Араньестад
AUC SKUC Arauca
AUG KAUG Augusta
AUH OMAA Абу-Даби
AUK PAUK Alakanuk
AUL - Aur Atoll
AUR LFLW Aurillac
AUS KAUS Остин
AUU YAUR Aurukun
AUX SWGN Araguaína
AVA ZUAS Аншун
AVK ZMAH Arvaikheer
AVL KAVL Asheville
AVN LFMV Avignon
AWA HALA Hawassa
AWZ OIAW Ахваз
AXA TQPF Вали
AXD LGAL Alexandroupolis
AXF ZBAL Bayanhot
AXJ RJDA Amakusa
AXM SKAR Armenia
AXP MYAP Spring Point
AXT RJSK Akita
AXU HAAX Axum
AYJ VEAY Faizabad
AYP SPHO Ayacucho
AYQ YAYE Yulara
AYT LTAI Анталья
AZA KIWA Mesa
AZD OIYY Yazd
AZN UZFA Andijan
AZO KAZO Kalamazoo
AZR DAUA Adrar
AZS MDCY Samana
BAH OBBI Манама
BAL LTCJ Батман
BAQ SKBQ Баранкиля
BAR ZJQH Qionghai
BAS AGGE Ballalae
BAV ZBOW Баотоу
BAX UNBB Барнаул
BAZ SWBC Barcelos
BBA SCBA Balmaceda
BBG NGTU Butaritari
BBI VEBS Бхубанешвар
BBK FBKE Kasane
BBM VDBG Battambang
BBN WBGZ Bario
BBO HCMI Berbera
BBQ TAPB Codrington
BBR TFFB Бас Тер
BBU LRBS Букурешт
BCA MUBA Baracoa
BCD RPVB Bacolod City
BCH WPEC Baucau
BCI YBAR Barcaldine
BCM LRBC Bacău
BCN LEBL Барселона
BCO HABC Jinka
BCU DNBC Баучи
BDA TXKF Гамильтон
BDB YBUD Bundaberg
BDH OIBL Bandar Lengeh
BDJ WAOO Banjarbaru
BDL KBDL Hartford
BDO WICC Бандунг
BDP VNCG Bhadrapur
BDQ VABO Вададара
BDS LIBR Brindisi
BDT FZFD Gbadolite
BDU ENDU Målselv
BEB EGPL Balivanich
BED KBED Bedford
BEF MNBL Bluefields
BEG LYBE Белград
BEK VIBY Барейли
BEL SBBE Белем
BEM GMMD Oulad Yaich
BEN HLLB Benina
BER EDDB Берлин
BES LFRB Брест
BET PABE Bethel
BEU YBIE Bedourie
BEW FQBR Беира
BEY OLBA Бейрут
BFD KBFD Bradford
BFF KBFF Scottsbluff
BFI KBFI Сиатъл
BFJ ZUBJ Бицзе
BFL KBFL Bakersfield
BFN FABL Bloemfontein
BFQ MPPI Puerto Piña
BFS EGAA Belfast
BFV VTUO Buriram
BFY ZSBA Бенгбу
BGA SKBG Bucaramanga
BGC LPBG Bragança
BGF FEFF Банги
BGG LTCU Bingöl
BGI TBPB Бриджтаун
BGK MZBG Big Creek
BGM KBGM Binghamton
BGO ENBR Bergen
BGR KBGR Bangor
BGW ORBI Багдад
BGY LIME Милан
BHB KBHB Bar Harbor
BHD EGAC Belfast
BHE NZWB Blenheim
BHH OEBH Bisha
BHI SAZB Bahía Blanca
BHJ VABJ Bhuj
BHK UZSB Бухара
BHM KBHM Birmingham
BHO VABP Бопал
BHQ YBHI Broken Hill
BHR VNBP Bharatpur
BHS YBTH Bathurst
BHU VABV Bhavnagar
BHV OPBW Бахавалпура
BHY ZGBH Beihai
BIA LFKB Bastia
BIH KBIH Bishop
BIK WABB Biak
BIL KBIL Billings
BIM MYBS South Bimini
BIO LEBB Билбао
BIQ LFBZ Biarritz
BIR VNVT Biratnagar
BIS KBIS Bismarck
BJA DAAE Béjaïa
BJB OIMN Bojnord
BJC KBJC Денвер
BJF ENBS Båtsfjord
BJL GBYD Банджул
BJM HBBA Бужумбура
BJR HABD Bahir Dar
BJV LTFE Бодрум
BJX MMLO Silao
BJZ LEBZ Бадахос
BKC PABL Buckland
BKG KBBG Branson
BKI WBKK Kota Kinabalu
BKK VTBS Бангкок
BKM WBGQ Bakalalan
BKN UTAN Balkanabat
BKO GABS Бамако
BKQ YBCK Blackall
BKS WIGG Bengkulu
BKW KBKW Beaver
BKZ HTBU Bukoba
BLA SVBC Барселона
BLB MPPA Панама
BLD KBVU Boulder City
BLE ESSD Borlange
BLI KBLI Bellingham
BLJ DABT Batna
BLL EKBI Billund
BLQ LIPE Болонья
BLR VOBL Бангалор
BLV KBLV Belleville
BLW HCMN Beledweyne
BLZ FWCL Блантайр
BMA ESSB Стокгольм
BME YBRM Broome
BMK EDWR Borkum
BMO VYBM Banmaw
BMR EDWZ Baltrum
BMU WADB Bima
BMV VVBM Буон Ма Тхуот
BMW DATM Bordj Badji Mokhtar
BMY NWWC Waala
BNA KBNA Нашвил
BNB FZGN Boende
BND OIKB Bandar Abbas
BNE YBBN Бризбейн
BNI DNBE Benin
BNK YBNA Ballina
BNN ENBN Brønnøy
BNS SVBI Barinas
BNX LQBK Mahovljani
BNY AGGB Anua
BOB NTTB Motu Mute
BOC MPBO Isla Colón
BOD LFBD Бардо
BOG SKBO Багата
BOH EGHH Bournemouth
BOI KBOI Boise
BOJ LBBG Burgas
BOM VABB Мумбаи
BON TNCB Кралендайк
BOO ENBO Bodø
BOR VLBK Ton Phueng
BOS KBOS Бостон
BOT AYET Bosset
BOY DFOO Бобо-Диуласо
BPE ZBDH Цинхуандао
BPL ZWBL Bole
BPN WALL Баликпапан
BPS SBPS Porto Seguro
BPX ZUBD Bangda
BPY FMNQ Besalampy
BQB YBLN Busselton
BQG UHNB Bogorodskoye
BQJ UEBB Batagay
BQK KBQK Brunswick
BQN TJBQ Aguadilla
BQS UHBB Благовещенск
BQT UMBB Берасьце
BQU TVSB Bequia
BRA SNBR Barreiras
BRB SSRS Barreirinhas
BRC SAZS San Carlos de Bariloche
BRD KBRD Brainerd
BRE EDDW Бремен
BRI LIBD Бари
BRL KBRL Burlington
BRM SVBM Баркизимето
BRN LSZB Берн
BRO KBRO Brownsville
BRQ LKTB Brno
BRR EGPR Eoligarry
BRS EGGD Bristol
BRU EBBR Брюссель
BRW PABR Utqiaġvik
BRX MDBH Barahona
BSA HCMF Bosaso
BSB SBBR Бразилиа
BSC SKBS Bahía Solano
BSD ZPBS Баошань
BSG FGBT Bata
BSK DAUB Biskra
BSO RPUO Basco
BSR ORMM Basra
BSX VYPN Pathein
BSZ UCFM Бишкек
BTC VCCB Batticaloa
BTH WIDD Батам
BTJ WITT Banda Aceh
BTK UIBB Братск
BTM KBTM Butte
BTR KBTR Baton Rouge
BTS LZIB Братислава
BTT PABT Bettles
BTU WBGB Bintulu
BTV KBTV Burlington
BTW WAOC Batu Licin
BUD LHBP Будапешт
BUF KBUF Buffalo
BUI WAVB Bokondini
BUN SKBU Buenaventura
BUQ FVJN Булавайо
BUR KBUR Burbank
BUS UGSB Батуми
BUT VQBT Jakar
BUU WIJB Muara Bungo
BUX FZKA Bunia
BUZ OIBB Bushehr
BVA LFOB Париж
BVB SBBV Boa Vista
BVC GVBA Rabil
BVE LFSL Brive
BVG ENBV Berlevåg
BVH SBVH Vilhena
BVJ USDB Bovanenkovo
BVS SNVS Breves
BWA VNBW Siddharthanagar
BWI KBWI Балтимор
BWK LDSB Gornji Humac
BWN WBSB Бандар-Сери-Бегаван
BWO UWSB Балаково
BWT YWYY Burnie
BXH UAAH Balkhash
BXR OIKM Bam
BXU RPME Butuan
BXY UAOL Байконур
BYK DIBK Буаке
BYM MUBY Bayamo
BYN ZMBH Bayankhongor
BYO SBDB Bonito
BYR EKLS Læsø
BZE MZBZ Belize City
BZG EPBY Bydgoszcz
BZI LTBF Balıkesir
BZK UUBP Брянск
BZL VGBR Barisal
BZN KBZN Bozeman
BZO LIPB Bolzano
BZR LFMU Béziers
BZV FCBB Бразавил
BZX ZUBZ Бачжун
CAB FNCA Cabinda
CAC SBCA Cascavel
CAE KCAE Columbia
CAF SWCA Carauari
CAG LIEE Кальяри
CAH VVCM Ca Mau City
CAI HECA Каир
CAJ SVCN Canaima
CAK KCAK Akron
CAL EGEC Campbeltown
CAN ZGGG Гуанчжоу
CAP MTCH Cap Haitien
CAT LPCS Cascais
CAU SNRU Caruaru
CAW SBCP Campos dos Goytacazes
CAY SOCA Matoury
CBB SLCB Кочабамба
CBH DAOR Béchar
CBO RPMC Datu Odin Sinsuat
CBQ DNCA Calabar
CBR YSCB Канбера
CBT FNCT Catumbela
CCA SLHI Chimore
CCC MUCC Cayo Coco
CCE HECP Новый Каир
CCF LFMK Carcassonne
CCJ VOCL Calicut
CCK YPCC West Island
CCM SSIM Criciúma
CCP SCIE Concepcion
CCR KCCR Concord
CCS SVMI Maiquetía
CCU VECC Калькута
CCV NVSF Craig Cove
CCZ MYBC Chub Cay
CDB PACD Cold Bay
CDC KCDC Cedar City
CDE ZBCD Ченгде
CDG LFPG Париж
CDP VOCP Kadapa
CDR KCDR Chadron
CDT LECH Castellón de la Plana
CDV PACV Cordova
CEC KCEC Crescent City
CEE ULWC Череповец
CEI VTCT Chiang Rai
CEK USCC Челябинск
CEL SSCN Canela
CEM PACE Central
CEN MMCN Ciudad Obregón
CEZ KCEZ Cortez
CFB SBCB Cabo Frio
CFE LFLC Клермон Феран
CFG MUCF Cienfuegos
CFK DAOI Chlef
CFN EIDL Donegal
CFR LFRK Кан
CFS YCFS Coffs Harbour
CFU LGKR Kerkyra
CGB SBCY Cuiabá
CGD ZGCD Чангде
CGH SBSP Сан-Паулу
CGI KCGI Cape Girardeau
CGK WIII Джакарта
CGM RPMH Mambajao
CGN EDDK Köln
CGO ZHCC Джънджоу
CGP VGEG Чаттограм
CGQ ZYCC Чангчуен
CGR SBCG Кампо Гранде
CGY RPMY Laguindingan
CHA KCHA Chattanooga
CHC NZCH Christchurch
CHH SPPY Chachapoyas
CHM SPEO Chimbote
CHO KCHO Charlottesville
CHQ LGSA Souda
CHS KCHS Charleston
CHT NZCI Te One
CHU PACH Chuathbaluk
CHX MPCH Changuinola
CHY AGGC Choiseul Bay
CIA LIRA Рим
CID KCID Cedar Rapids
CIF ZBCF Chifeng
CIH ZBCZ Чанджъ
CIJ SLCO Cobija
CIK PACI Chalkyitsik
CIT UAII Шымкент
CIU KCIU Kincheloe
CIW TVSC Canouan
CIX SPHI Chiclayo
CIY LICB Comiso
CJA SPJR Cajamarca
CJB VOCB Коимбатор
CJC SCCF Calama
CJJ RKTU Cheongju
CJL OPCH Chitral
CJM VTSE Chumphon
CJN WICN Cijulang
CJS MMCS Сиудад Хуарес
CJU RKPC Jeju City
CJZ SJZA Cajazeiras
CKB KCKB Bridgeport
CKD PACJ Crooked Creek
CKG ZUCK Чунцин
CKH UESO Chokurdah
CKS SBCJ Parauapebas
CKW YCHK Christmas Creek Mine
CKX - Chicken
CKY GUCY Конакри
CKZ LTBH Чанакале
CLD KCRQ Carlsbad
CLE KCLE Cleveland
CLJ LRCL Cluj-Napoca
CLL KCLL College Station
CLO SKCL Кали
CLP PFCL Clarks Point
CLQ MMIA Colima
CLT KCLT Шарлотт
CLV SBCN Caldas Novas
CLY LFKC Calvi
CMB VCBI Коломбо
CME MMCE Ciudad del Carmen
CMF LFLB Chambéry
CMG SBCR Corumbá
CMH KCMH Калумбус
CMI KCMI Savoy
CMN GMMN Казабланка
CMU AYCH Kundiawa
CMW MUCM Camaguey
CMX KCMX Hancock
CNF SBCF Бело Оризонте
CNI ZYCH Dalian
CNJ YCCY Cloncurry
CNM KCNM Carlsbad
CNN VOKN Kannur
CNP BGCO Neerlerit Inaat
CNQ SARC Corrientes
CNS YBCS Cairns
CNX VTCC Чианг-Май
CNY KCNY Moab
COD KCOD Cody
COK VOCI Kochi
COO DBBB Катану
COR SACO Кордава
COS KCOS Colorado Springs
COU KCOU Columbia
COV LTDB Тарс
CPD YCBP Coober Pedy
CPE MMCP Campeche
CPH EKCH Копенгаген
CPO SCAT Copiapo
CPR KCPR Casper
CPT FACT Кейптаун
CPV SBKG Campina Grande
CPX TJCP Culebra
CQW ZUWL Wulong
CRA LRCV Craiova
CRD SAVC Comodoro Rivadavia
CRI MYCI Colonel Hill
CRK RPLC Mabalacat
CRL EBCI Брюссель
CRM RPVF Catarman
CRP KCRP Corpus Christi
CRV LIBC Isola di Capo Rizzuto
CRW KCRW Charleston
CRZ UTAV Türkmenabat
CSA EGEY Colonsay
CSG KCSG Columbus
CSH ULAS Solovetsky Islands
CSK GOGS Cap Skirring
CSW MMSL Cabo San Lucas
CSX ZGHA Чангша
CSY UWKS Чебоксары
CTA LICC Катания
CTC SANC Catamarca
CTD MPCE Chitré
CTG SKCG Картахена
CTL YBCV Charleville
CTM MMCM Chetumal
CTS RJCC Сапара
CTU ZUUU Чэнду
CUA MMDA Comondú
CUC SKCC Кукута
CUE SECU Cuenca
CUF LIMZ Levaldigi
CUK MZCK Caye Caulker
CUL MMCL Кулиакан
CUM SVCU Cumaná
CUN MMUN Канкун
CUP SVCP Carúpano
CUQ YCOE Coen
CUR TNCC Вилемстад
CUU MMCU Чивава
CUZ SPZO Cusco
CVM MMCV Ciudad Victoria
CVN KCVN Clovis
CVQ YCAR Carnarvon
CVU LPCR Corvo
CWA KCWA Mosinee
CWB SBCT Коуритиба
CWC UKLN Chernivtsi
CWJ ZPCW Lincang
CWL EGFF Cardiff
CXB VGCB Cox's Bazar
CXI PLCH Kiritimati
CXJ SBCX Caxias Do Sul
CXP WAHL Cilacap
CYA MTCA Les Cayes
CYB MWCB West End
CYC MZCP Caye Chapel
CYF PACK Chefornak
CYI RCKU Shuishang
CYO MUCL Cayo Largo del Sur
CYP RPVC Calbayog City
CYS KCYS Cheyenne
CYT PACY Yakataga
CYU RPLO Cuyo
CYX UESS Cherskiy
CYZ RPUY Cauayan City
CZE SVCR Coro
CZH MZCZ Corozal
CZL DABC Constantine
CZM MMCZ Cozumel
CZS SBCZ Cruzeiro Do Sul
CZU SKCZ Corozal
CZX ZSCG Чанджоу
DAB KDAB Daytona Beach
DAC VGHS Даака
DAD VVDN Да Нанг
DAL KDAL Далас
DAM OSDI Дамаск
DAR HTDA Дар ас-Салом
DAT ZBDT Датун
DAU AYDU Daru
DAV MPDA David
DAX ZUDX Дачжоу
DBA OPDB Dalbandin
DBB HEAL El Alamein
DBC ZYBA Baicheng
DBO YSDU Dubbo
DBQ KDBQ Dubuque
DBR VEDH Darbhanga
DBV LDDU Dubrovnik
DCA KDCA Вашингтон
DCF TDCF Canefield
DCM LFCK Castres
DCY ZUDC Garzê
DDC KDDC Dodge City
DDG ZYDD Дандун
DDR ZUDR Xigazê
DEA OPDG Dera Ghazi Khan
DEB LHDC Debrecen
DEC KDEC Decatur
DED VIDN Dehradun
DEE UHSM Yuzhno-Kurilsk
DEF OIAD Dezful
DEL VIDP Дели
DEM HADD Dembidollo
DEN KDEN Денвер
DEX WAVD Dekai
DFW KDFW Dallas-Fort Worth
DGA MZPB Dangriga
DGH VEDO Deoghar
DGO MMDO Durango
DGT RPVD Dumaguete City
DHM VIGG Kangra
DHN KDHN Dothan
DHX WARD Kediri
DIA OTBD Доха
DIB VEMN Dibrugarh
DIE FMNA Antisiranana
DIG ZPDQ Diqing
DIJ LFSD Дижон
DIK KDIK Dickinson
DIL WPDL Дили
DIN VVDB Dien Bien Phu
DIR HADR Dire Dawa
DIU VADU Diu
DIY LTCC Diyarbakır
DJB WIJJ Jambi
DJE DTTJ Mellita
DJG DAAJ Djanet
DJJ WAJJ Sentani
DKA DNKT Катсина
DKR GOOY Дакар
DLA FKKD Дуала
DLC ZYTL Далянь
DLE LFGJ Dole
DLG PADL Dillingham
DLH KDLH Duluth
DLI VVDL Далат
DLM LTBS Даламан
DLR UHHD Дальнереченск
DLU ZPDL Dali
DLZ ZMDZ Dalanzadgad
DMB UADD Тараз
DME UUDD Москва
DMK VTBD Бангкок
DMM OEDF Ad Dammam
DMU VEMR Dimapur
DND EGPN Dundee
DNH ZLDH Dunhuang
DNK UKDD Днепр
DNR LFRD Dinard
DNZ LTAY Денизли
DOD HTDO Дадома
DOG HSDN Dongola
DOH OTHH Доха
DOL LFRG Deauville
DOM TDPD Marigot
DOP VNDP Dolpa
DOV KDOV Dover
DOY ZSDY Дунъин
DPL RPMG Dipolog
DPO YDPO Devonport
DPS WADD Денпасар
DPT UEBD Deputatskiy
DQA ZYDQ Дацин
DQM OODQ Duqm
DRG PADE Deering
DRJ SMDA Drietabbetje
DRO KDRO Durango
DRP RPLK Legazpi
DRS EDDC Дрезден
DRV VRMD Baa Atoll
DRW YPDN Darwin
DSD TFFA Grande Anse
DSE HADC Dessie
DSI KDTS Destin
DSM KDSM Des Moines
DSN ZBDS Ордос
DSO ZKSD Sŏndŏng-ni
DSS GOBD Дакар
DSY VDDS Ta Noun
DTB WIMN Siborong-Borong
DTM EDLW Дортмунд
DTR - Decatur
DTU ZYDU Heihe
DTW KDTW Detroit
DUB EIDW Дублин
DUD NZDN Dunedin
DUJ KDUJ Dubois
DUM WIBD Dumai
DUR FALE Дурбан
DUS EDDL Düsseldorf
DUT PADU Unalaska
DVL KDVL Devils Lake
DVO RPMD Даваа
DWB FMNO Soalala
DWC OMDW Дубай
DWD OEDM Dawadmi
DXB OMDB Дубай
DXJ ZGXX Xiangxi
DYG ZGDY Zhangjiajie
DYR UHMA Анадырь
DYU UTDD Душанбе
DZA FMCZ Dzaoudzi
DZH ZUDA Дачжоу
DZN UAKD Zhezkazgan
EAA PAEG Eagle
EAM OENG Najran
EAR KEAR Kearney
EAS LESO Hondarribia
EAT KEAT Wenatchee
EAU KEAU Eau Claire
EAX SMEG Kwatta
EBA LIRJ Campo nell'Elba
EBB HUEN Entebbe
EBD HSOB El-Obeid
EBJ EKEB Esbjerg
EBL ORER Arbil
ECN LCEN Tymbou
ECP KECP Panama City Beach
EDI EGPH Edinburgh
EDL HKEL Eldoret
EDO LTFD Edremit
EDR YPMP Pormpuraaw
EEK PAEE Eek
EGC LFBE Bergerac
EGE KEGE Eagle
EGO UUOB Белгород
EGS BIEG Egilsstaðir
EGX PAII Egegik
EHU ZHEC Ежоу
EIE UNII Енисейск
EIN EHEH Eindhoven
EJA SKEJ Barrancabermeja
EJH OEWJ Al Wajh
EKO KEKO Elko
EKS UHSK Shakhtyorsk
ELD KELD El Dorado
ELF HSFS El Fasher
ELG DAUE El Menia
ELH MYEH North Eleuthera
ELI PFEL Elim
ELP KELP Ел Пасо
ELQ OEGS Qassim
ELS FAEL East London
ELU DAUO Guemar
EMD YEML Emerald
EME EDWE Emden
EMK PAEM Emmonak
ENA PAEN Kenai
ENE WATE Ende
ENF EFET Enontekio
ENH ZHES Enshi
ENI RPEN El Nido
ENO SGEN Encarnación
ENT PKMA Eniwetok Atoll
ENU DNEN Enegu
ENY ZLYA Yan'an
EOH SKMD Меделин
EOI EGED Eday
EPR YESP Esperance
EPU EEPU Pärnu
EQS SAVE Esquel
ERC LTCD Ерзинджан
ERF EDDE Ерфурт
ERH GMFK Errachidia
ERI KERI Erie
ERL ZBER Erenhot
ERS FYWE Виндхук
ERZ LTCE Ерзурум
ESB LTAC Анкара
ESC KESC Escanaba
ESD KORS Eastsound
ESL URWI Элиста
ESM SETN Tachina
ESR SCES El Salvador
ESU GMMI Essaouira
ETM LLER Eilat
ETR SERO Santa Rosa
ETZ LFJL Goin
EUG KEUG Eugene
EUN GMML El Aaiún
EUX TNCE Oranjestad
EVE ENEV Evenes
EVG ESND Sveg
EVN UDYZ Ереван
EVV KEVV Evansville
EWB KEWB New Bedford
EWN KEWN New Bern
EWR KEWR Нью-Йорк
EYP SKYP Yopal
EYW KEYW Key West
EZE SAEZ Буэнос-Айрес
EZS LTCA Elazığ
FAE EKVG Vágar
FAI PAFA Fairbanks
FAO LPFR Faro
FAR KFAR Fargo
FAT KFAT Fresno
FAY KFAY Fayetteville
FBD OAFZ Fayzabad
FBE SSFB Francisco Beltrão
FBM FZQA Лубумбаши
FCA KGPI Kalispell
FCN ETMN Wurster Nordseeküste
FCO LIRF Рим
FDE ENBL Førde
FDF TFFF Фор де Франс
FDH EDNY Friedrichshafen
FDU FZBO Bandundu
FEC SDIY Feira de Santana
FEG UZFF Фергана
FEN SBFN Fernando de Noronha
FEZ GMFF Saïss
FGU NTGB Fangatau
FHZ NTKH Fakahina
FIE EGEF Fair Isle
FIH FZAA Киншаса
FJR OMFJ Ель-Фуджайра
FKB EDSB Rheinmünster
FKI FZIC Кисангани
FKQ WASF Fakfak
FKS RJSF Sukagawa
FLA SKFL Florencia
FLG KFLG Flagstaff
FLL KFLL Майами
FLN SBFL Florianópolis
FLO KFLO Флоренция
FLR LIRQ Firenze
FLS YFLI Whitemark
FLW LPFL Santa Cruz das Flores
FLZ WIMS Sibolga
FMA SARF Formosa
FMI FZRF Kalemie
FMM EDJA Memmingen
FMO EDDG Greven
FMT VRQF Faresmaathodaa
FNA GFLL Фрийтаун
FNC LPMA Funchal
FND - Funadhoo
FNJ ZKPY Пхеньян
FNT KFNT Flint
FOA EGFO Foula
FOC ZSFZ Фуджоу
FOD KFOD Fort Dodge
FOG LIBF Фоджа
FON MRAN La Fortuna
FPO MYGF Freeport
FRA EDDF Франкфурт-на-Майне
FRD KFHR Friday Harbor
FRL LIPK Форли
FRO ENFL Florø
FRS MGMM San Benito
FRW FBPM Francistown
FSC LFKF Figari
FSD KFSD Sioux Falls
FSH WIMI Singkil
FSM KFSM Fort Smith
FSP LFVP Saint-Pierre
FTE SAWC El Calafate
FTI NSFQ Fitiuta Village
FTU FMSD Tôlanaro
FTW KFTW Форт Ворт
FUE GCFV El Matorral
FUJ RJFE Goto
FUK RJFF Фукуока
FUN NGFU Funafuti
FUO ZGFS Фошан
FWA KFWA Fort Wayne
FYJ ZYFY Fuyuan
FYN ZWFY Fuyun
FYU PFYU Fort Yukon
GAE DTTG Gabès
GAF DTTF Gafsa
GAJ RJSC Higashine
GAL PAGA Galena
GAM PAGM Gambell
GAN VRMG Gan
GAQ GAGO Gao
GAU VEGT Гаухати
GAX FOGX Gamba
GAY VEGY Gaya
GBB UBBQ Gabala
GBE FBSK Габаронэ
GBI VOGB Kalaburagi
GBJ TFFM Grand-Bourg
GBZ NZGB Claris
GCC KGCC Gillette
GCH OIAH Gachsaran
GCI EGJB Сейнт Питър Порт
GCK KGCK Garden City
GCM MWCR Джордж Таун
GCN KGCN Grand Canyon - Tusayan
GDB VAGD Gondia
GDE HAGO Gode
GDL MMGL Гвадалахара
GDN EPGD Gdańsk
GDQ HAGN Azezo
GDT MBGT Коберн Таун
GDV KGDV Glendive
GDX UHMM Магадан
GDZ URKG Геленджик
GEA NWWM Нумеа
GEC LCGK Lefkoniko
GEG KGEG Spokane
GEL SBNM Santo Ângelo
GEM FGMY Mengomeyén
GEO SYCJ Джорджтаун
GER MUNG Nueva Gerona
GES RPMR Генерал-Сантос
GET YGEL Moonyoonooka
GEV ESNG Gällivare
GFF YGTH Griffith
GFK KGFK Grand Forks
GGF SNYA Almeirim
GGG KGGG Longview
GGJ SSGY Guaíra
GGR HCGR Garowe
GGS SAWR Gobernador Gregores
GGT MYEF Moss Town
GGW KGGW Glasgow
GHA DAUG El Atteuf
GHB MYEM Governor's Harbour
GHT HLGT Ghat
GIB LXGB Гибралтар
GID HBBE Гитеге
GIG SBGL Рио-де-Жанейро
GIL OPGT Gilgit
GIS NZGS Gisborne
GIZ OEGN Jizan
GJA MHNJ Guanaja
GJL DAAV Tahir
GJT KGJT Grand Junction
GKA AYGA Goronka
GKK VRMO Huvadhu Atoll
GKN PAGK Gulkana
GLA EGPF Glasgow
GLF MRGF Golfito
GLH KGLH Greenville
GLK HCMR Galcaio
GLT YGLA Gladstone
GLV PAGL Golovin
GMA FZFK Gemena
GMB HAGM Gambela
GME UMGG Gomel
GMO DNGO Gombe
GMP RKSS Сеул
GMQ ZLGL Golog
GNB LFLS Гренобл
GND TGPY Сент-Джоржес
GNJ UBBG Ганджа
GNS WIMB Gunungsitoli
GNU - Goodnews
GNV KGNV Gainesville
GNY LTCS Şanlıurfa
GOA LIMJ Genova
GOH BGGH Нук
GOI VOGO Vasco da Gama
GOJ UWGG Нижний Новгород
GOM FZNA Goma
GOP VEGK Горакпур
GOQ ZLGM Golmud
GOT ESGG Göteborg
GOU FKKR Garoua
GOV YPGV Nhulunbuy
GOX VOGA Mopa
GOY UNIT Tura
GPA LGRX Patras
GPB SSGG Guarapuava
GPI SKGP Guapi
GPS SEGS Isla Baltra
GPT KGPT Gulfport
GRB KGRB Green Bay
GRJ FAGG George
GRK KGRK Fort Cavazos
GRO LEGE Барселона
GRQ EHGG Groningen
GRR KGRR Grand Rapids
GRU SBGR Сан-Паулу
GRV URMG Грозный
GRW LPGR Santa Cruz da Graciosa
GRX LEGR Гранада
GRZ LOWG Feldkirchen bei Graz
GSM OIKQ Qeshm
GSO KGSO Greensboro
GST PAGS Gustavus
GSV UWSG Саратов
GTA AGOK Gatokae
GTE YGTE Groote Eylandt
GTF KGTF Great Falls
GTO WAMG Gorontalo
GUA MGGT Гватемала
GUB MMGR San Quintín
GUC KGUC Gunnison
GUM PGUM Вёска Аганья
GUP KGUP Gallup
GUR AYGN Gurney
GUW UATG Атирау
GUZ SNGA Guarapari
GVA LSGG Женева
GVR SBGV Governador Valadares
GWD OPGW Gurandani
GWL VIGR Гвалиор
GWT EDXW Sylt
GXF OYSY Seiyun
GXG FNNG Negage
GXH ZLXH Gannan
GYA SLGM Guayaramerín
GYD UBBB Баку
GYE SEGU Гуаякил
GYM MMGM Guaymas
GYN SBGO Гойас
GYS ZUGU Guangyuan
GYU ZLGY Guyuan
GYY KGYY Gary
GYZ YGRM Cosmo Newbery
GZG ZUGZ Garzê
GZO AGGN Gizo
GZP LTFG Аланья
GZT LTAJ Газиантеп
HAA ENHK Hasvik
HAC RJTH Hachijojima
HAD ESMT Halmstad
HAH FMCH Морони
HAJ EDDV Ганновер
HAK ZJHK Хайкоу
HAL FYHI Halali
HAM EDDH Гамбург
HAN VVNB Ханой
HAQ VRMH Haa Dhaalu Atoll
HAS OEHL Hail
HAU ENHD Karmøy
HAV MUHA Гавана
HBA YMHB Hobart
HBE HEAX Александрий
HBQ ZLHB Haibei
HBX VOHB Хубли-Дхарвад
HCJ ZGHC Hechi
HCR PAHC Holy Cross
HCZ ZGCZ Чэньчжоу
HDD OPKD Хайдарабад
HDF EDAH Zirchow
HDG ZBHD Хандан
HDK VRBK Kulhudhuffushi
HDM OIHH Hamadan
HDN KHDN Hayden
HDO VIDX Газиабад
HDS FAHS Hoedspruit
HDY VTSS Хатъяй
HEA OAHR Guzara
HEH VYHH Heho
HEI EDXB Oesterdeichstrich
HEK ZYHE Heihe
HEL EFHK Хельсинки
HER LGIR Heraklion
HET ZBHH Хох хот
HFA LLHA Haifa
HFE ZSOF Хефей
HFN BIHN Höfn
HFS ESOH Råda
HFT ENHF Hammerfest
HGA HCMH Hargeisa
HGD YHUG Hughenden
HGH ZSHC Ханчжоу
HGI VEHO Hollongi
HGL EDXH Helgoland
HGN VTCH Mae Hong Son
HGO DIKO Korhogo
HGR KHGR Hagerstown
HGU AYMH Mount Hagen
HHN EDFH Франкфурт-на-Майне
HHQ VTPH Хуа Хин
HHR KHHR Hawthorne
HHZ NTGH Hikueru
HIA ZSSH Хуайань
HIB KHIB Hibbing
HID YHID Horn
HII KHII Lake Havasu City
HIJ RJOA Хиросима
HIL HASL Shilavo
HIN RKPS Sacheon
HIR AGGH Хониара
HJB ZWHJ Hejing
HJJ ZGCJ Huaihua
HJR VEKO Khajuraho
HKD RJCH Hakodate
HKG VHHH Гонконг
HKN AYHK Kimbe
HKT VTSP Пхукет
HLA FALA Ёганесбург
HLD ZBLA Hailar
HLE FHSH Джеймстаун
HLH ZBUL Ulanhot
HLN KHLN Helena
HLP WIHH Джакарта
HLZ NZHN Hamilton
HMA USHH Ханты-Мансийск
HMB HESG Suhaj
HME DAUH Hassi Messaoud
HMI ZWHM Hami
HMO MMHO Гермосильо
HMS WAGB Muara Teweh
HMV ESUT Hemavan
HNA RJSI Hanamaki
HND RJTT Токио
HNH PAOH Hoonah
HNM PHHN Hana
HNS PAHN Haines
HNY ZGHY Хънян
HOB KHOB Hobbs
HOF OEAH Hofuf
HOG MUHG Holguin
HOI NTTO Otepa
HOK YHOO Lajamanu
HOM PAHO Homer
HOR LPHR Horta
HOT KHOT Hot Springs
HOU KHOU Хьюстон
HOV ENOV Ørsta
HPA NFTL Lifuka
HPB PAHP Hooper Bay
HPG ZHSN Shennongjia
HPH VVCI Хайфон
HPN KHPN White Plains
HQL ZWTK Tashikuergan
HQQ ZHQQ Аньян
HRB ZYHB Харбин
HRE FVRG Хараре
HRG HEGN Хургада
HRH VIAH Алигарх
HRI VCRI Mattala
HRL KHRL Harlingen
HRO KHRO Harrison
HSA UAIT Turkıstan
HSC ZGSG Шаогуан
HSG RJFS Saga
HSL PAHL Huslia
HSN ZSZS Чжоушань
HSR VAHS Раджкот
HSS VIHR Hisar
HSV KHSV Huntsville
HTA UIAA Чита
HTG UOHH Khatanga
HTN ZWTN Hotan
HTS KHTS Huntington
HTT ZLHX Mengnai
HTY LTDA Антакия
HUG MGHT Huehuetenango
HUH NTTH Fare
HUN RCYU Hualien City
HUO ZBHZ Holingol
HUS PAHU Hughes
HUU SPNC Huánuco
HUX MMBT Huatulco
HUZ ZGHZ Хойчжоу
HVB YHBA Hervey Bay
HVD ZMKD Khovd
HVG ENHV Honningsvåg
HVN KHVN New Haven
HVR KHVR Havre
HWR VIHX Halwara
HXD ZLDL Delingha
HYA KHYA Hyannis
HYD VOHS Хайдарабад
HYN ZSLQ Тайчжоу
HYS KHYS Hays
HZA ZSHZ Хеце
HZG ZLHZ Ханьчжун
HZH ZUNP Liping
IAA UOII Igarka
IAD KIAD Вашингтон
IAG KIAG Niagara Falls
IAH KIAH Хьюстон
IAM DAUZ In Aménas
IAN PAIK Kiana
IAO RPNS Del Carmen
IAR UUDL Ярославль
IAS LRIA Iaşi
IBA DNIB Ибадан
IBB SEII Puerto Villamil
IBE SKIB Ibagué
IBR RJAH Omitama
IBZ LEIB Ibiza
ICC SVIE Isla de Coche
ICI NFCI Cicia
ICN RKSI Сеул
ICT KICT Wichita
IDA KIDA Idaho Falls
IDR VAID Индаур
IEG EPZG Nowe Kramsko
IFJ BIIS Ísafjörður
IFN OIFM Исфахан
IFO UKLI Ivano-Frankivsk
IGA MYIG Matthew Town
IGD LTCT Iğdır
IGG PAIG Igiugig
IGR SARI Puerto Iguazu
IGT URMS Сунжа
IGU SBFI Foz do Iguaçu
IIA EIMN Inis Meáin
IJK USII Ижевск
IKA OIIE Тегеран
IKG UCFK Karakol
IKI RJDB Iki
IKO PAKO Nikolski
IKS UEST Tiksi
IKT UIII Иркутск
IKU UCFL Tamchy
ILD LEDA Лерида
ILF CZBD Ilford
ILG KILG Wilmington
ILI PAIL Iliamna
ILM KILM Wilmington
ILO RPVI Cabatuan
ILP NWWE Île des Pins
ILQ SPLO Ilo
ILS MSSS Сан Салвадор
IMF VEIM Imphal
IMK VNST Simikot
IMP SBIZ Imperatriz
IMT KIMT Kingsford
INB MZSV Independence
INC ZLIC Инчуан
IND KIND Индианаполис
INH FQIN Inhambane
INI LYNI Ниш
INL KINL International Falls
INN LOWI Innsbruck
INO FZBA Inongo
INQ EIIR Inis Oírr
INU ANYN Ярен
INV EGPE Inverness
INZ DAUI In Salah
IOA LGIO Ioannina
IOM EGNS Castletown
IOR EIIM Inis Mór
IOS SBIL Ilhéus
IPC SCIP Isla De Pascua
IPH WMKI Ипо
IPI SKIP Ipiales
IPL KIPL Imperial
IPN SBIP Ipatinga
IPT KIPT Williamsport
IQM ZWCM Qiemo
IQN ZLQY Цинъян
IQQ SCDA Iquique
IQT SPQT Iquitos
IRA AGGK Kirakira
IRC PACR Circle
IRG YLHR Lockhart River
IRJ SANL La Rioja
IRK KIRK Kirksville
IRP FZJH Isiro
IRZ SWTP Santa Isabel do Rio Negro
ISA YBMA Mount Isa
ISB OPIS Attock
ISE LTFC Испарта
ISG ROIG Ishigaki
ISK VAOZ Насик
ISP KISP Islip
IST LTFM Стамбул
ISU ORSJ Сулеймания
ITB SBIH Itaituba
ITH KITH Ithaca
ITM RJOO Осака
ITO PHTO Hilo
ITU UHSI Kurilsk
IUE NIUE Алофи
IVC NZNV Invercargill
IVL EFIV Ivalo
IWA UUBI Иваново
IWD KIWD Ironwood
IWJ RJOW Masuda
IWK RJOI Iwakuni
IXA VEAT Agartala
IXB VEBD Siliguri
IXC VICG Чандигар
IXD VEAB Allahabad
IXE VOML Mangaluru
IXG VOBM Belgaum
IXI VELR Lilabari
IXJ VIJU Jammu
IXK VAKS Keshod
IXL VILH Leh
IXM VOMD Мадурай
IXP VIPK Pathankot
IXR VERC Ранчи
IXS VEKU Silchar
IXU VAAU Аурангабад
IXY VAKE Kandla
IXZ VOPB Port Blair
IZA SBZM Juiz de Fora
IZO RJOC Izumo
IZT MMIT Ixtepec
JAC KJAC Jackson
JAE SPJE Jaén
JAF VCCJ Jaffna
JAI VIJP Джайпур
JAN KJAN Jackson
JAU SPJJ Jauja
JAV BGJN Ilulissat
JAX KJAX Джаксънвил
JBB WARE Jember
JBK ZWQT Qitai
JBQ MDJB La Isabela
JBR KJBR Jonesboro
JCL LKCS České Budějovice
JDF SBJF Juiz de Fora
JDH VIJO Джодхпур
JDO SBJU Juazeiro do Norte
JDZ ZSJD Jingdezhen
JED OEJN Джидда
JEE MTJE Carrefour Sanon
JEG BGAA Aasiaat
JEJ - Ailinglapalap Atoll
JER EGJJ St. Peter
JFK KJFK Нью-Йорк
JFR BGPT Paamiut
JGA VAJM Jamnagar
JGB VEJR Jagdalpur
JGD ZYJD Jiagedaqi
JGN ZLJQ Jiayuguan
JGS ZSGS Ji'an
JHB WMKJ Джохор Бахру
JHG ZPJH Jinghong
JHM PHJH Lahaina
JHS BGSS Sisimiut
JIB HDAM Djibouti City
JIC ZLJC Jinchang
JIJ HAJJ Jijiga
JIM HAJM Jimma
JIO WAPM Tiakur
JIQ ZUQJ Qianjiang
JIU ZSJJ Дзюдзян
JJD SBJE Cruz
JJG SBJA Jaguaruna
JJM HKMK Meru-Kinna
JJN ZSQZ Цюаньчжоу
JJU BGQO Qaqortoq
JKG ESGJ Jönköping
JKR VNJP Janakpur
JLG VAJL Jalgaon
JLN KJLN Joplin
JLR VAJB Джабалпур
JMJ ZPJM Pu'er
JMK LGMK Mykonos
JMO VNJS Jomsom
JMS KJMS Jamestown
JMU ZYJM Jiamusi
JNB FAOR Ёганесбург
JNG ZSJG Цзинин
JNU PAJN Juneau
JNX LGNX Naxos
JNZ ZYJZ Цзиньчжоу
JOE EFJO Joensuu
JOG WAHH Yogyakarta
JOI SBJV Жоинвиле
JOL RPMJ Jolo
JOS DNJO Джос
JPA SBJP Жоао Песоа
JPE SNEB Paragominas
JPR SBJI Ji-Paraná
JPY SDTK Paraty
JQA BGUQ Uummannaq
JRH VEJT Jorhat
JRO HTKJ Arusha
JSI LGSK Skiathos
JSJ ZYJS Jiansanjiang
JSK OIZJ Bandar-e-Jask
JSO - Sobral
JSR VGJR Jashore
JST KJST Johnstown
JSU BGMQ Maniitsoq
JTC SBAE Bauru
JUB HJJJ Джуба
JUH ZSJH Chizhou
JUI EDWJ Juist
JUJ SASJ San Salvador de Jujuy
JUL SPJL Juliaca
JUM VNJL Jumla
JUV BGUK Upernavik
JUZ ZSJU Цюйчжоу
JXA ZYJX Jixi
JYV EFJY Jyväskylän Maalaiskunta
JZH ZUJZ Ngawa
KAA FLKS Kasama
KAB FVKB Kariba
KAC OSKL Qamishli
KAD DNKA Кадуна
KAI SYKA Kaieteur Falls
KAJ EFKI Kajaani
KAL PAKV Kaltag
KAN DNKN Кано
KAO EFKS Kuusamo
KAT NZKT Awanui
KAW VYKT Kawthoung
KAX YKBR Kalbarri
KBC - Birch Creek
KBL OAKB Кабул
KBR WMKC Kota Baharu
KBU WAOK Stagen
KBV VTSG Krabi
KCA ZWKC Kuqa
KCG PAJC Chignik
KCH WBGG Kuching
KCM LTCN Кахраманмараш
KCQ - Chignik Lake
KCT VCCK Galle
KCY UNKM Красноярск
KCZ RJOK Nankoku
KDD OPKH Khuzdar
KDH OAKN Kandahar
KDI WAWW Kendari
KDL EEKA Kärdla
KDM VRMT Huvadhu Atoll
KDO VRMK Kadhdhoo
KDU OPSD Skardu
KDV NFKD Vunisea
KEB - Nanwalek
KEF BIKF Рейкьявик
KEJ UNEE Кемерово
KEP VNNG Nepalgunj
KER OIKK Kerman
KET VYKG Kengtung
KEW - Keewaywin
KFP PAKF False Pass
KGA FZUA Канага
KGD UMKK Калининград
KGF UAKK Karaganda
KGI YPKG Broadwood
KGK PAJZ Koliganek
KGL HRYR Кигали
KGP USRK Когалым
KGT ZUKD Garzê
KGX PAGX Grayling
KHE UKOH Kherson
KHG ZWSH Kashgar
KHH RCKH Гаосюн
KHI OPKC Карачи
KHK OIBQ Khark
KHM VYKI Kanti
KHN ZSCN Нанчан
KHS OOKB Khasab
KHT OAKS Khost
KHV UHHH Хабаровск
KHX - Kihihi
KHZ NTKA Kauehi
KIE AYIQ Kieta
KIF - Kingfisher Lake
KIJ RJSN Ниигата
KIK ORKK Киркук
KIM FAKM Kimberley
KIN MKJP Кингстон
KIR EIKY Farranfore
KIS HKKI Kisumu
KIX RJBB Осака
KJA UNKL Красноярск
KJB VOKU Orvakal
KJH ZUKJ Kaili
KJI ZWKN Burqin
KJT WICA Kertajati
KKA PAKK Koyuk
KKC VTUK Кхонкэн
KKE NZKK Kerikeri
KKH PADY Kongiganak
KKI PFZK Akiachak
KKJ RJFR Китакюсю
KKN ENKR Kirkenes
KKR NTGK Raitahiti
KKS OIFK Kashan
KKW FZCA Kikwit
KKX RJKI Kikai
KLG PALG Kalskag
KLH VAKP Kolhapur
KLN PALB Larsen Bay
KLO RPVK Kalibo
KLP WAGF Seruyan
KLR ESMQ Kalmar
KLU LOWK Klagenfurt am Wörthersee
KLV LKKV Karlovy Vary
KLW PAKW Klawock
KLX LGKL Kalamata
KMA AYKM Kerema
KMC OEKK King Khaled Military City
KME HRZA Kamembe
KMG ZPPP Куенминг
KMI RJFM Miyazaki
KMJ RJFT Кумамото
KMN FZSB Kamina
KMO PAMB Manokotak
KMQ RJNK Kanazawa
KMS DGSI Кумаси
KMW UUBA Кострома
KND FZOA Kindu
KNG WASK Kaimana
KNH RCBS Shang-I
KNK PFKK Kokhanok
KNO WIMM Beringin
KNQ NWWD Koné
KNU VEKA Канпур
KNW PANW New Stuyahok
KNX YPKU Kununurra
KOA PHKO Kailua-Kona
KOC NWWK Koumac
KOE WATT Kupang
KOJ RJFK Kagoshima
KOP VTUW Nakhon Phanom
KOS VDSV Preah Sihanouk
KOT PFKO Kotlik
KOV UACK Кокшетау
KOW ZSGZ Ганьчжоу
KOZ - Ouzinkie
KPN PAKI Kipnuk
KPO RKTH Pohang
KPV PAPE Perryville
KPW UHMK Keperveem
KQA PAUT Akutan
KQH VIKG Ajmer
KQR YKAR Karara
KQT UTDT Бохтар
KRC WIJI Sungai Penuh
KRE HBBO Kirundo
KRF ESNK Nyland
KRI AYKK Kikori
KRK EPKK Balice
KRL ZWKL Korla
KRN ESNQ Kiruna
KRO USUU Курган
KRP EKKA Karup
KRR URKK Краснодар
KRS ENCN Kristiansand
KRT HSSK Картум
KRW UTAK Turkmenbaşy
KRY ZWKM Karamay
KSA PTSA Okat
KSC LZKZ Košice
KSD ESOK Karlstad
KSF EDVK Calden
KSH OICC Kermanshah
KSL HSKA Kassala
KSM PASM St Mary's
KSN UAUU Костанай
KSO LGKA Argos Orestiko
KSQ UZSK Karshi
KSR WAWH Benteng
KSU ENKB Kvernberget
KSY LTCF Kars
KSZ ULKK Котлас
KTA YPKA Karratha
KTD RORK Kitadaitōjima
KTG WIOK Ketapang
KTI VDTI Пнампень
KTM VNKT Катманду
KTN PAKT Ketchikan
KTP MKTP Tinson Pen
KTS PFKT Brevig Mission
KTT EFKT Kittilä
KTW EPKT Katowice
KUA WMKD Kuantan
KUD WBKT Kudat
KUF UWWW Самара
KUH RJCK Kushiro
KUK PFKA Kasigluk
KUL WMKK Куала-Лумпур
KUM RJFC Yakushima
KUN EYKA Kaunas
KUS BGKK Kulusuk
KUT UGKO Кутаиси
KUU VIBR Bhuntar
KUV RKJK Gunsan
KVA LGKV Kavala
KVC PAVC King Cove
KVG AYKV Kavieng
KVL PAVL Kivalina
KVM UHMO Markovo
KVO LYKV Kraljevo
KVX USKK Киров
KWA PKWA Kwajalein
KWB WAHU Karimunjawa
KWE ZUGY Гуейян
KWG UKDR Kryvyi Rih
KWI OKKK Эль-Кувейт
KWJ RKJJ Кванджу
KWK PAGG Kwigillingok
KWL ZGKL Гуейлин
KWM YKOW Kowanyama
KWN PAQH Quinhagak
KWT PFKW Kwethluk
KWZ FZQM Колвези
KXB WAWP Kolaka
KXK UHKK Комсомольск-на-Амуре
KXO HUKI Kisoro
KYA LTAN Кония
KYK PAKY Karluk
KYP VYKP Kyaukpyu
KYS GAKD Kayes
KYU PFKU Koyukuk
KYZ UNKY Кызыл
KZI LGKZ Kozani
KZN UWKD Казань
KZO UAOO Ак-Мечеть
KZR LTBZ Altıntaş
LAD FNLU Луанда
LAE AYNZ Lae
LAF KLAF West Lafayette
LAJ SBLJ Lages
LAK CYKD Aklavik
LAL KLAL Lakeland
LAN KLAN Lansing
LAO RPLI Laoag City
LAP MMLP La Paz
LAQ HLLQ Al Albraq
LAR KLAR Laramie
LAS KLAS Лас-Вегас
LAU HKLU Lamu
LAW KLAW Lawton
LAX KLAX Лос-Анджелес
LBB KLBB Lubbock
LBC EDHL Lübeck
LBD UTDL Ходжент
LBE KLBE Latrobe
LBF KLBF North Platte
LBG LFPB Париж
LBL KLBL Liberal
LBP - Long Banga
LBR SWLB Lábrea
LBS NFNL Labasa
LBU WBKL Labuan
LBV FOOL Либрвил
LBW WAQJ Long Bawan
LCA LCLK Larnaca
LCB SWBG Pontes e Lacerda
LCE MHLC La Ceiba
LCG LECO Culleredo
LCH KLCH Lake Charles
LCJ EPLL Łódź
LCK KLCK Калумбус
LCR SKHZ La Chorrera
LCX ZSLO Лунъянь
LCY EGLC Лондон
LDB SBLO Londrina
LDG ULAL Leshukonskoye
LDS ZYLD Yichun
LDU WBKD Lahad Datu
LDX SOOM Saint-Laurent-du-Maroni
LEA YPLM Exmouth
LEB KLEB Lebanon
LEC SBLE Lençóis
LED ULLI Санкт-Петербург
LEI LEAM Алмерия
LEJ EDDP Schkeuditz
LEN LELN La Virgen del Camino
LET SKLT Leticia
LEU LESU La Seu d'Urgell Pyrenees and Andorra
LEV NFNB Bureta
LEX KLEX Lexington
LFM OISR Lamerd
LFQ ZBLF Линфен
LFT KLFT Lafayette
LFW DXXX Ламэ
LGA KLGA Нью-Йорк
LGB KLGB Long Beach
LGG EBLG Grâce-Hollogne
LGI MYLD Deadman's Cay
LGK WMKL Langkawi
LGL WBGF Long Datih
LGW EGKK Лондон
LGZ ZUSH Shannan
LHE OPLA Лахор
LHL UBLC Lachin
LHR EGLL Лондон
LHS SAVH Las Heras
LHW ZLLL Ланджоу
LIF NWWL Lifou
LIL LFQQ Lesquin
LIM SPJC Лима
LIN LIML Милан
LIO MRLM Limón
LIR MRLB Liberia
LIS LPPT Лиссабон
LIT KLIT Little Rock
LIW VYLK Loikaw
LJG ZPLJ Lijiang
LJU LJLJ Zgornji Brnik
LKA WATL Tiwatobi
LKI WIML Lubang
LKL ENNA Lakselv
LKM WAMI Lolak
LKN ENLK Leknes
LKO VILK Лакнау
LLA ESPA Luleå
LLB ZULB Qiannan
LLF ZGLG Юнчжоу
LLK UBBL Lankaran
LLO WAFD Palopo
LLV ZBLL Lüliang
LLW FWKI Lumbadzi
LMA PAMH Minchumina
LMC SKNA La Macarena
LMM MMLM Los Mochis
LMN WBGJ Limbang
LMP LICD Lampedusa
LMY AYLM Lake Murray
LNB NVSM Lamen Bay
LNE NVSO Lonorore
LNJ ZPLC Lincang
LNK KLNK Lincoln
LNL ZLLN Longnan
LNO YLEO Leonora
LNS KLNS Lancaster
LNU WAQM Malinau
LNV AYKY Londolovit
LNY PHNY Lanai City
LNZ LOWL Linz
LOD NVSG Longana
LOH SECA La Toma
LOP WADL Mataram
LOS DNMM Лагас
LPD SKLP La Pedrera
LPF ZUPS Люпаньшуй
LPI ESSL Linköping
LPK UUOL Липецк
LPL EGGP Liverpool
LPM NVSL Lamap
LPP EFLP Лаппенранта
LPQ VLLB Luang Phabang
LPS - Lopez
LQM SKLG Puerto Leguízamo
LRD KLRD Laredo
LRE YLRE Longreach
LRH LFBH La Rochelle
LRM MDLR La Romana
LRR OISL Lar
LRU KLRU Las Cruces
LSA AYKA Losuia
LSC SCSE La Serena-Coquimbo
LSE KLSE La Crosse
LSH VYLS Lashio
LSP SVJC Paraguaná
LSR WIMU Kutacane
LST YMLT Launceston
LSY YLIS Lismore
LTD HLTD Ghadames
LTI ZMAT Altai
LTK OSLK Латакия
LTM SYLT Lethem
LTN EGGW Лондон
LTO MMLT Loreto
LTT LFTZ Saint-Tropez
LTU VALT Latur
LTX SELT Latacunga
LUA VNLK Lukla
LUD FYLZ Luderitz
LUG LSZA Agno
LUK KLUK Cincinnati
LUM ZPMS Dehong
LUN FLKK Лусака
LUP PHLU Kalaupapa
LUQ SAOU San Luis
LUR PALU Cape Lisburne
LUV WAPF Langgur
LUX ELLX Люксембург
LUZ EPLB Lublin
LVI FLHN Livingstone
LVO YLTN Laverton
LWB KLWB Lewisburg
LWN UDSG Александраполь
LWO UKLL Лавов
LWS KLWS Lewiston
LWY WBGW Lawas
LXA ZULS Shannan
LXG VLLN Luang Namtha
LXR HELX Луксор
LYA ZHLY Лаян
LYC ESNL Lycksele
LYG ZSLG Ляньюньган
LYH KLYH Lynchburg
LYI ZSLY Линьи
LYP OPFA Файсалабад
LYR ENSB Longyearbyen
LZG ZULA Нанчунг
LZH ZGZH Лючжоу
LZN RCFG Matsu
LZO ZULZ Луджоу
LZY ZUNZ Nyingchi
MAA VOMM Ченай
MAB SBMA Marabá
MAD LEMD Мадрид
MAF KMAF Midland
MAG AYMD Madang
MAH LEMH Mahón
MAJ PKMJ Majuro Atoll
MAK HSSM Malakal
MAM MMMA Matamoros
MAO SBEG Манаус
MAR SVMC Маракаибо
MAZ TJMZ Mayaguez
MBA HKMO Мамбаса
MBD FAMM Mafeking
MBE RJEB Monbetsu
MBI HTGW Mbeya
MBJ MKJS Montego Bay
MBL KMBL Manistee
MBS KMBS Freeland
MBT RPVJ Masbate
MBW YMMB Мелбурн
MBX LJMB Maribor
MCE KMCE Merced
MCG PAMC McGrath
MCI KMCI Kansas City
MCK KMCK McCook
MCN KMCN Macon
MCO KMCO Orlando
MCP SBMQ Macapá
MCV YMHU McArthur River Mine
MCW KMCW Mason City
MCX URML Махачкала
MCY YBSU Maroochydore
MCZ SBMO Масейо
MDC WAMM Manado
MDE SKRG Меделин
MDG ZYMD Мудандзян
MDI DNMK Makurdi
MDK FZEA Mbandaka
MDL VYMD Мандалай
MDQ SAZM Mar del Plata
MDT KMDT Harrisburg
MDU AYMN Mendi
MDW KMDW Чикаго
MDZ SAME Mendoza
MEB YMEN Essendon Fields
MEC SEMT Manta
MED OEMA Medina
MEE NWWR Maré
MEG FNMA Malanje
MEH ENMH Mehamn
MEI KMEI Meridian
MEL YMML Мелбурн
MEM KMEM Memphis
MEQ WITC Kuala Pesisir
MEX MMMX Мехико
MFA HTMA Kilindoni
MFE KMFE McAllen
MFG OPMF Музафарабад
MFJ NFMO Moala
MFK RCMT Matsu
MFM VMMC Nossa Senhora do Carmo
MFR KMFR Medford
MFU FLMF Mfuwe
MGA MNMG Манагва
MGB YMTG Mount Gambier
MGC KMGC Michigan City
MGF SBMG Maringá
MGH FAMG Margate
MGM KMGM Montgomery
MGQ HCMM Магадыша
MGW KMGW Morgantown
MGZ VYME Mkeik
MHC SCPQ Dalcahue
MHD OIMM Машхад
MHG EDFM Мангейм
MHH MYAM Marsh Harbour
MHK KMHK Manhattan
MHM AGOB Manaoba
MHQ EFMA Mariehamn
MHT KMHT Manchester
MHU YHOT Mount Hotham
MIA KMIA Майами
MID MMMD Мерида
MIG ZUMY Миенян
MII SBML Marília
MIM YMER Merimbula
MIR DTMB Monastir
MIU DNMA Маидугури
MJE - Majkin
MJF ENMS Mosjøen
MJI HLLM Триполи
MJK YSHK Denham
MJM FZWA Мбужи-Майи
MJN FMNM Mahajanga
MJT LGMT Mytilene
MJY UNIM Motygino
MJZ UERR Мирней
MKE KMKE Milwaukee
MKG KMKG Muskegon
MKK PHMK Kaunakakai
MKL KMKL Jackson
MKM WBGK Mukah
MKP NTGM Makemo
MKQ WAKK Merauke
MKU FOOK Makokou
MKW WAUU Manokwari
MKY YBMK Mackay
MKZ WMKM Malacca
MLA LMML Валета
MLB KMLB Melbourne
MLE VRMM Мале
MLG WARA Маланг
MLI KMLI Moline
MLL PADM Marshall
MLM MMMM Морелия
MLN GEML Melilla
MLU KMLU Monroe
MLW GLMR Монрови
MLX LTAT Малатия
MLY PAML Manley Hot Springs
MMB RJCM Ōzora
MMD ROMD Minamidaito
MMH KMMH Mammoth Lakes
MMJ RJAF Matsumoto
MMK ULMM Мурманск
MMO GVMA Vila do Maio
MMX ESMS Malmö
MMY ROMY Miyakojima
MMZ OAMN Maymana
MNC FQNC Nacala
MNG YMGD Maningrida
MNI TRPG Gerald's Park
MNJ FMSM Mananjary
MNL RPLL Манила
MNT - Minto
MNU VYMM Mawlamyine
MNX SBMY Manicoré
MOB KMOB Mobile
MOC SBMK Montes Claros
MOF WATC Waioti
MOG VYMS Mong Hsat
MOH WAFO Morowali
MOJ SMMO Moengo
MOL ENML Årø
MOQ FMMV Morondava
MOT KMOT Minot
MOU PAMO Mountain Village
MOV YMRB Moranbah
MOZ NTTM Moorea-Maiao
MPA FYKM Mpacha
MPC WIGM Muko Muko
MPH RPVE Caticlan
MPM FQMA Мапуто
MPN EGYP Mount Pleasant
MPW UKCM Mariupol
MPY SOOA Maripasoula
MQC LFVM Miquelon
MQF USCM Магнитогорск
MQJ UEMA Khonuu
MQL YMIA Mildura
MQM LTCR Мардин
MQN ENRA Mo i Rana
MQP FAKN Mbombela
MQS TVSM Lovell
MQT KSAW Gwinn
MQX HAMK Mekele
MRA HLMS Misrata
MRE HKMS Serena
MRI PAMR Anchorage
MRU FIMP Plaine Magnien
MRV URMM Минеральные Воды
MRX OIAM Mahshahr
MRY KMRY Monterey
MRZ YMOR Moree
MSA CZMD Muskrat Dam
MSJ RJSM Misawa
MSL KMSL Muscle Shoals
MSN KMSN Madison
MSO KMSO Missoula
MSP KMSP Minneapolis
MSQ UMMS Минск
MSR LTCK Muş
MSS KMSS Massena
MST EHBK Maastricht
MSU FXMM Масеру
MSY KMSY New Orleans
MSZ FNMO Moçâmedes
MTF HAMT Mizan Teferi
MTJ KMTJ Montrose
MTP KMTP Montauk
MTR SKMR Montería
MTT MMMT Cosoleacaque
MTY MMMY Мантэрэй
MUA AGGM Munda
MUB FBMN Maun
MUC EDDM Мюнхен
MUE PHMU Waimea
MUH HEMM Марса-Матрух
MUN SVMT Maturín
MUR WBGM Marudi
MUU SIRI Maraú
MUX OPMT Мултан
MUZ HTMU Musoma
MVB FOON Franceville
MVD SUMU Ciudad de la Costa
MVF SBMS Mossoró
MVP SKMU Mitú
MVQ UMOO Mogilev
MVR FKKL Maroua
MVY KMVY Martha's Vineyard
MWA KMWA Marion
MWL KMWL Mineral Wells
MWQ VYMW Magway
MWX RKJB Muan
MWZ HTMW Мванза
MXH AYMR Moro
MXL MMML Мексикали
MXP LIMC Милан
MXV ZMMN Mörön
MXW ZMMG Mandalgobi
MXX ESKM Mora
MXZ ZGMX Мэйчжоу
MYA YMRY Moruya
MYD HKML Malindi
MYE RJTQ Miyakejima
MYG MYMM Abraham Bay Settlement
MYJ RJOM Matsuyama
MYK KMYK May Creek
MYL KMYL McCall
MYP UTAM Mary
MYQ VOMY Mysore
MYR KMYR Myrtle Beach
MYT VYMK Myitkyina
MYU PAMY Mekoryuk
MYW HTMT Mtwara
MYY WBGR Miri
MZG RCQC Huxi
MZH LTAP Амасия
MZI GAMB Sévaré
MZL SKMZ Manizales
MZO MUMZ Manzanillo
MZQ FAMU Mkuze
MZR OAMS Mazar-i-Sharif
MZS VIMB Морадабад
MZT MMMZ Mazatlàn
MZV WBMU Mulu
NAA YNBR Narrabri
NAG VANP Нагпур
NAJ UBBN Nakhchivan
NAL URMN Нальчик
NAM WAPN Namniwel
NAN NFFN Nadi
NAO ZUNC Нанчунг
NAP LIRN Неаполь
NAQ BGQQ Qaanaaq
NAS MYNN Насау
NAT SBSG Натал
NAV LTAZ Nevşehir
NBC UWKE Нижнекамск
NBE DTNH Enfidha
NBJ FNBJ Луанда
NBN FGAN San Antonio de Palé
NBO HKJK Найроби
NBS ZYBS Baishan
NCA MBNC North Caicos
NCN PFCB Chenega
NCU UZNN Нукус
NCY LFLP Annecy
NDB GQPP Nouadhibou
NDC VOND Nanded
NDG ZYQQ Цицикар
NDJ FTTJ Нджамена
NDR GMMW Al Aaroui
NDU FYRU Rundu
NDY EGES Sanday
NEC SAZO Necochea
NER UELL Нерюнгри
NEV TKPN Charlestown
NFG USRN Нефтеюганск
NGB ZSNB Нинбо
NGE FKKN N'Gaoundéré
NGI NFNG Ngau
NGK UHSN Nogliki
NGO RJGG Tokoname
NGQ ZUAL Shiquanhe
NGS RJFU Nagasaki
NHV NTMD Nuku Hiva
NIB PAFS Nikolai
NIM DRRN Ниамей
NIU NTKN Naiu Atoll
NJC USNN Нижневартовск
NJF ORNI Najaf
NKC GQNO Нуакшот
NKG ZSNJ Нанкин
NKM RJNA Нагоя
NKT LTCV Şırnak
NLA FLSK Ndola
NLD MMNL Nuevo Laredo
NLG PAOU Nelson Lagoon
NLH ZPNL Ninglang
NLK YSNF Burnt Pine
NLT ZWNL Xinyuan
NLU MMSM Мехико
NMA UZFN Наманган
NME PAGT Nightmute
NMF VRDA Noonu Atoll
NMI VANM Navi Mumbai
NNG ZGNN Нанин
NNM ULAM Нарьян-Мар
NNR EICA Inverin
NNY ZHNY Наньян
NOB MRNS Nicoya
NOC EIKN Charlestown
NOD EDWS Norddeich
NOJ USRO Ноябрьск
NOP LTCM Sinop
NOS FMNN Nosy Be
NOU NWWW Нумеа
NOV FNHU Huambo
NOZ UNWW Новокузнецк
NPE NZNR Napier
NPL NZNP New Plymouth
NPT KUUU Newport
NQN SAZN Neuquén
NQU SKNQ Nuquí
NQY EGHQ Newquay
NQZ UACC Астана
NRA YNAR Narrandera
NRD EDWY Norderney
NRK ESSP Norrköping
NRL EGEN North Ronaldsay
NRN EDLV Weeze
NRR TJRV Ceiba
NRT RJAA Токио
NSH OINN Nowshahr
NSI FKYS Яунде
NSK UOOO Норильск
NSN NZNS Nelson
NST VTSF Nakhon Si Thammarat
NTE LFRS Нант
NTG ZSNT Нантун
NTL YWLM Williamtown
NTN YNTN Normanton
NTQ RJNW Wajima
NTT NFTP Niuatoputapu
NUE EDDN Нирнберг
NUI PAQT Nuiqsut
NUL PANU Nulato
NUM OENN Sharma
NUP PPIT Nunapitchuk
NUS NVSP Norsup
NUX USMU Novy Urengoy
NVA SKNV Neiva
NVI UZSA Navoi
NVT SBNF Navegantes
NYA USHN Нягань
NYI DGSN Sunyani
NYK HKNL Gathiuru
NYM USMM Надым
NYO ESKN Стокгольм
NYT VYNT Нейпьидо
NYU VYBG Nyaung U
NZC SPZA Nazca
NZG UIUN Nizhneangarsk
NZH ZBMZ Manzhouli
NZL ZBZL Zhalantun
OAJ KOAJ Richlands
OAK KOAK Oakland
OAL SSKW Cacoal
OAX MMOX Oaxaca
OBN EGEO North Connel
OBO RJCB Obihiro
OBU PAOB Kobuk
OBX AYOB Obo
OCC SECO Coca
OCE KOXB Ocean City
OCJ MKBS Boscobel
ODB LEBA Кордава
ODE EKOD Odense
ODN WBGI Long Seridan
ODO UIKB Бодайбо
ODY VLOS Oudomsay
OEC WPOC Oecussi-Ambeno
OER ESNO Örnsköldsvik
OES SAVN San Antonio Oeste
OFU NSAS Ofu
OGD KOGD Ogden
OGG PHOG Kahului
OGL SYEC Ogle
OGN ROYN Yonaguni
OGS KOGS Ogdensburg
OGU LTCB Орду
OGX DAUU Ouargla
OGZ URMO Владикавказ
OHD LWOH Ohrid
OHE ZYMH Mohe
OHO UHOO Okhotsk
OHS OOSH Suhar
OIM RJTO Izu Oshima
OIT RJFO Oita
OJU WAFU Tojo Una-Una
OKA ROAH Naha
OKC KOKC Оклахома
OKD RJCO Сапара
OKE RJKB Wadomari
OKI RJNO Okinoshima
OKJ RJOB Окаяма
OKL WAJO Oksibil
OLA ENOL Ørland
OLB LIEO Olbia
OLF KOLF Wolf Point
OLH - Old Harbor
OLJ NVSZ Olpoi
OLM KOLM Olympia
OLP YOLD Olympic Dam
OLZ UEMO Olyokminsk
OMA KOMA Omaha
OMD FYOG Oranjemund
OME PAOM Nome
OMH OITR Urmia
OMN UZTZ Zomin
OMO LQMO Mostar
OMR LROD Oradea
OMS UNOO Омск
OND FYOA Ondangwa
ONJ RJSR Kitaakita
ONQ LTAS Zonguldak
ONT KONT Ontario
ONX MPEJ Colón
OOK PAOO Toksook Bay
OOL YBCG Gold Coast
OOM YCOM Cooma
OPF KOPF Майами
OPO LPPR Porto
OPP SNSM Salinópolis
OPS SBSI Sinop
OPU AYBM Balimo
ORB ESOE Örebro
ORD KORD Чикаго
ORF KORF Norfolk
ORG SMZO Парамарибо
ORH KORH Worcester
ORI - Port Lions
ORK EICK Cork
ORN DAOO Es-Sénia
ORT PAOR Northway
ORU SLOR Oruro
ORV PFNO Noorvik
ORY LFPO Париж
ORZ MZAM Orange Walk
OSD ESNZ Östersund
OSI LDOS Osijek
OSL ENGM Осло
OSR LKMT Mošnov
OSS UCFO Ош
OST EBOS Oostende
OSW UWOR Орск
OSY ENNM Namsos
OTH KOTH North Bend
OTP LROP Otopeni
OTS - Anacortes
OTZ PAOT Kotzebue
OUA DFFD Уагадугу
OUD GMFO Ahl Angad
OUI LFEC Ushant
OUZ GQPZ Zouérate
OVB UNNT Новосибирск
OVD LEAS Ranón
OVS USHS Советский
OWB KOWB Owensboro
OXB GGOV Бисао
OYE FOGO Oyem
OZC RPMO Ozamiz
OZG GMAZ Zagora
OZZ GMMZ Ouarzazate
PAB VEBU Bilaspur
PAC MPMG Albrook
PAD EDLP Büren
PAE KPAE Everett
PAG RPMP Pagadian
PAH KPAH Paducah
PAP MTPP Порт о Пренс
PAS LGPA Paros
PAT VEPT Патна
PAV SBUF Paulo Afonso
PAZ MMPA Poza Rica
PBC MMPB Пуебла
PBD VAPR Porbandar
PBG KPBG Plattsburgh
PBH VQPR Paro
PBI KPBI West Palm Beach
PBM SMJP Парамарибо
PBO YPBO Paraburdoo
PBR MGPB Puerto Barrios
PBU VYPT Putao
PCL SPCL Pucallpa
PCN NZPN Koromiko
PCR SKPC Puerto Carreño
PDA SKPD Puerto Inírida
PDB - Pedro Bay
PDG WIEE Паданг
PDK KPDK Atlanta
PDL LPPD Ponta Delgada
PDM MPPD Pedasí
PDP SULS Punta del Este
PDS MMPG Piedras Negras
PDT KPDT Pendleton
PDV LBPD Plovdiv
PDX KPDX Портланд
PED LKPD Pardubice
PEE USPP Пермь
PEG LIRZ Перуджа
PEI SKPE Pereira
PEK ZBAA Пекин
PEM SPTU Puerto Maldonado
PEN WMKP Penang
PER YPPH Перт
PES ULPB Петрозаводск
PET SBPK Pelotas
PEU MHPL Puerto Lempira
PEV LHPP Pécs
PEW OPPS Пешавар
PEX UUYP Печора
PEZ UWPP Пенза
PFB SBPF Passo Fundo
PFO LCPH Paphos
PFQ OITP Parsabad
PFR FZVS Ilebo
PGA KPGA Page
PGD KPGD Punta Gorda
PGH VIPT Pantnagar
PGK WIKK Pangkal Pinang
PGM - Port Graham
PGU OIBP Khiyaroo
PGV KPGV Greenville
PGZ SBPG Ponta Grossa
PHB SBPB Parnaíba
PHC DNPO Порт Харкурт
PHE YPPD Port Hedland
PHF KPHF Newport News
PHG DNPM Порт Харкурт
PHH VNPR Pokhara
PHL KPHL Филаделфиа
PHO PAPO Point Hope
PHS VTPP Phitsanulok
PHW FAPH Phalaborwa
PHX KPHX Феникс
PIA KPIA Peoria
PIB KPIB Moselle
PIE KPIE Pinellas Park
PIH KPIH Pocatello
PIP PAPN Pilot Point
PIR KPIR Pierre
PIT KPIT Pittsburgh
PIU SPUR Piura
PIZ PPIZ Point Lay
PJA ESUP Pajala
PJM MRPJ Puerto Jimenez
PKA PAPK Napaskiak
PKB KPKB Parkersburg
PKC UHPP Петропавловск-Камчатский
PKE YPKS Parkes
PKN WAGI Pangkalanbun
PKR VNPK Pokhara
PKU WIBB Пеканбару
PKV ULOO Псков
PKX ZBAD Пекин
PKY WAGG Palangkaraya
PKZ VLPS Pakse
PLJ MZPL Placencia
PLM WIPP Палембанг
PLN KPLN Pellston
PLO YPLC Port Lincoln
PLQ EYPA Palanga
PLS MBPV Providenciales
PLW WAFF Palu
PLX UASS Семей
PLZ FAPE Порт Елизабет
PMC SCTE Puerto Montt
PMF LIMP Парма
PMG SBPP Ponta Porã
PMI LEPA Palma de Mallorca
PMO LICJ Палерма
PMQ SAWP Perito Moreno
PMR NZPM Palmerston North
PMV SVMG Isla Margarita
PMW SBPJ Palmas
PMY SAVY Puerto Madryn
PNA LEPP Памплона
PND MZPG Punta Gorda
PNK WIOO Понтианак
PNL LICG Pantelleria
PNP AYGR Popondetta
PNQ VAPO Пуна
PNR FCPP Пуэнт-Нуар
PNS KPNS Pensacola
PNT SCNT Puerto Natales
PNY VOPC Пондишери
PNZ SBPL Petrolina
POA SBPA Порто Алегре
POG FOOG Port Gentil
POL FQPB Pemba
POM AYPY Порт Морсби
POP MDPP Puerto Plata
POR EFPO Pori
POS TTPP Порт оф Спейн
POZ EPPO Poznań
PPB SBDN Presidente Prudente
PPE MMPE Puerto Peñasco
PPG NSTU Пага-Пага
PPK UACP Петропавел
PPN SKPP Popayán
PPP YBPN Proserpine
PPS RPVP Puerto Princesa
PPT NTAA Папеете
PQI KPQI Presque Isle
PQQ YPMQ Port Macquarie
PQS - Pilot Station
PRA SAAP Parana
PRC KPRC Prescott
PRG LKPR Прага
PRM LPPM Portimão
PRN BKPR Prishtina
PSA LIRP Пиза
PSC KPSC Pasco
PSD HEPS Порт-Саид
PSE TJPS Ponce
PSG PAPG Petersburg
PSM KPSM Portsmouth
PSO SKPS Chachagüí
PSP KPSP Palm Springs
PSR LIBP Пескара
PSS SARP Posadas
PSY SFAL Порт Стенли
PSZ SLPS Puerto Suárez
PTA PALJ Port Alsworth
PTG FAPP Polokwane
PTH PAPH Port Heiden
PTO SBPO Pato Branco
PTP TFFR Pointe-à-Pitre
PTU PAPM Platinum
PTY MPTO Tocumen
PUB KPUB Pueblo
PUD SAWD Puerto Deseado
PUJ MDPC Punta Cana
PUQ SCCI Punta Arenas
PUS RKPK Бусан
PUU SKAS Puerto Asís
PUW KPUW Pullman
PUY LDPL Pula
PUZ MNPC Puerto Cabezas
PVA SKPV Providencia
PVG ZSPD Шанхай
PVH SBPV Porto Velho
PVK LGPZ Preveza
PVR MMPR Puerto Vallarta
PVU KPVU Provo
PWE UHMP Apapelgino
PWM KPWM Portland
PWQ UASP Павлодар
PXH YPMH Mount Eba
PXM MMPS Puerto Escondido
PXO LPPS Vila Baleira
PXR VTUJ Surin
PXU VVPK Плеику
PYJ UERP Yakutia
PYK OIIP Карай
PYT SNZR Paracatu
PZB FAPM Пиетермарицбург
PZH OPZB Fort Sandeman
PZI ZUZH Паньчжихуа
PZO SVPR Guyana City
PZU HSPN Port Sudan
QBC CYBD Bella Coola
QOW DNIM Owerri
QRO MMQT Querétaro
QRW DNSU Okpe
QSF DAAS Sétif
QSR LIRI Салерно
QSZ ZWSC Shache
QUO DNAI Uyo
RAB AYTK Kokopo
RAE OERR Arar
RAH OERF Rafha
RAI GVNP Прая
RAK GMMX Маракеш
RAO SBRP Рибейран-Прету
RAP KRAP Rapid City
RAR NCRG Аваруа
RAS OIGG Rasht
RBA GMME Рабат
RBB SWBR Borba
RBQ SLRQ Rurrenabaque
RBR SBRB Rio Branco
RBV AGRM Ramata
RBY PARY Ruby
RCB FARB Richards Bay
RCE - Roche Harbor
RCH SKRH Riohacha
RDD KRDD Redding
RDM KRDM Redmond
RDO EPRA Radom
RDP VEDG Durgapur
RDV - Red Devil
REC SBRF Ресифе
REG LICR Реджо-ди-Калабрия
REL SAVT Rawson
REN UWOO Оренбург
RER MGRT Retalhuleu
RES SARE Resistencia
RET ENRS Røst
REU LERS Reus
REW - Rewa
REX MMRX Reynosa
RFP NTTR Uturoa
RGA SAWE Rio Grande
RGK UNBG Горно-Алтайск
RGL SAWG Rio Gallegos
RGN VYYY Рангун
RGO ZKHM Hoemun-ri
RHD SANR Termas de Río Hondo
RHI KRHI Rhinelander
RHO LGRP Rhodes
RHT ZBAR Badanjilin
RIA SBSM Santa Maria
RIB SLRI Riberalta
RIC KRIC Richmond
RIH MPSM Río Hato
RIS RJER Rishiri
RIW KRIW Riverton
RIX EVRA Рига
RIY OYRN Mukalla
RIZ ZSRZ Жичжао
RJA VORY Madhurapudi
RJH VGRJ Раджшахи
RJK LDRI Rijeka
RJM WASN Waisai
RJN OIKR Rafsanjan
RKD KRKD Rockland
RKE EKRK Roskilde
RKS KRKS Rock Springs
RKT OMRK Рас-аль-Хайма
RKV BIRK Рейкиявик
RKZ ZURK Xigazê
RLG ETNL Laage
RLK ZBYZ Баян Нур
RMA YROM Roma
RMF HEMA Marsa Alam
RMI LIPR Римини
RML VCCC Каломба
RMO LUKK Кишинёв
RMP PFMP Rampart
RMQ RCMQ Тайжун
RMU LEMI Corvera
RMZ USTJ Тобольск
RNB ESDF Ronneby
RNJ RORY Yoron
RNN EKRN Rønne
RNO KRNO Reno
ROA KROA Roanoke
ROB GLRB Монрови
ROC KROC Rochester
ROI VTUV Roi Et
ROK YBRK Rockhampton
ROO SBRD Rondonópolis
ROS SAAR Расарыа
ROT NZRO Rotorua
ROV URRP Ростов-на-Дону
ROW KROW Roswell
RPR VERP Райпур
RQA ZWRQ Ruoqiang Town
RRG FIMR Port Mathurin
RRJ SBJR Рио-де-Жанейро
RRR NTKO Raroia
RRS ENRO Røros
RSA SAZR Santa Rosa
RSD MYER Rock Sound
RSH PARS Russian Mission
RSI OERS Hanak
RST KRST Rochester
RSU RKJY Yeosu
RSW KRSW Fort Myers
RTA NFNR Rotuma
RTB MHRO Coxen Hole
RTM EHRD Роттердам
RUA HUAR Arua
RUH OERK Ар-Рияд
RUL VRQM Maavaarulu
RUN FMEE Sainte-Marie
RUS AGGU Marau
RUT KRUT Rutland
RVE SKSA Saravena
RVK ENRM Rørvik
RVN EFRO Rovaniemi
RWN UKLR Rivne
RXS RPVR Roxas City
RYB UUBK Рыбинск
RYK OPRK Rahim Yar Khan
RYO SAWT Rio Turbio
RZE EPRZ Jasionka
RZR OINR Ramsar
RZV LTFO Ризе
SAB TNCS Zion's Hill
SAF KSAF Santa Fe
SAG VASD Kakadi
SAH OYSN Сана
SAI VDSA Siem Reap
SAL MSLP Сан Салвадор
SAN KSAN Сан Диего
SAP MHLM Сан Педро Сула
SAV KSAV Savannah
SAW LTFJ Стамбул
SBA KSBA Santa Barbara
SBD KSBD San Bernardino
SBH TFFJ Густави
SBN KSBN South Bend
SBP KSBP San Luis Obispo
SBT USDA Sabetta
SBW WBGS Sibu
SBY KSBY Salisbury
SBZ LRSB Sibiu
SCC PASC Deadhorse
SCK KSCK Stockton
SCL SCEL Сантьяго
SCM PACM Scammon Bay
SCN EDDR Saarbrücken
SCO UATE Актау
SCQ LEST Santiago de Compostela
SCR ESKS Malung-Sälen
SCT OYSQ Mori
SCU MUCU Santiago
SCV LRSV Suceava
SCW UUYY Сыктывкар
SCY SEST Puerto Baquerizo Moreno
SDD FNUB Lubango
SDE SANE Santiago del Estero
SDF KSDF Louisville
SDJ RJSS Natori
SDK WBKS Sandakan
SDN ENSD Sandane
SDP PASD Sand Point
SDQ MDSD Санто Доминго
SDR LEXJ Сантандер
SDS RJSD Sado
SDU SBRJ Рио-де-Жанейро
SDW VOSR Chipi
SDY KSDY Sidney
SEA KSEA Сиатъл
SEB HLLS Sabha
SEK UESK Srednekolymsk
SEN EGMC Лондон
SET SNHS Serra Talhada
SEU HTSN Seronera
SEZ FSIA Виктори
SFA DTTX Sfax
SFB KSFB Orlando
SFC TFFC St-François
SFG TFFG Grand Case
SFJ BGSF Kangerlussuaq
SFL GVSF São Filipe
SFN SAAV Santa Fe
SFO KSFO Сан-Франциско
SFS RPLB Olongapo
SFT ESNS Skellefteå
SGC USRR Сургут
SGD EKSB Sønderborg
SGF KSGF Springfield
SGN VVTS Хошимин
SGU KSGU St George
SGY PAGY Skagway
SHA ZSSS Шанхай
SHB RJCN Nakashibetsu
SHC HASR Shire Inda Selassie
SHD KSHD Weyers Cave
SHE ZYTX Шеньян
SHF ZWHZ Shihezi
SHG PAGH Shungnak
SHH PASH Shishmaref
SHI RORS Miyakojima
SHJ OMSJ Шарджа
SHL VEBI Shillong
SHM RJBD Shirahama
SHO FDSK Mpaka
SHR KSHR Sheridan
SHS ZHJZ Дзинджоу
SHV KSHV Shreveport
SHW OESH Sharurah
SHY HTSY Shinyanga
SID GVAC Espargos
SIF VNSI Simara
SIG TJIG Сан Хуан
SIH VNDT Silgadi Doti
SIN WSSS Сингапур
SIP UKFF Симферополь
SIS FASS Sishen
SIT PASI Sitka
SJC KSJC Сан Хозе
SJD MMSD San José del Cabo
SJE SKSJ San José Del Guaviare
SJI RPUH San Jose
SJJ LQSA Сараева
SJK SBSJ Сан-Жозе-дус-Кампус
SJL SBUA São Gabriel da Cachoeira
SJO MROC Сан Хозе
SJP SBSR São José do Rio Preto
SJT KSJT San Angelo
SJU TJSJ Сан Хуан
SJW ZBSJ Шижяжуан
SJZ LPSJ Velas
SKB TKPK Бастер
SKD UZSS Самарканд
SKG LGTS Салоники
SKH VNSK Surkhet
SKK PFSH Shaktoolik
SKN ENSK Hadsel
SKO DNSO Сокото
SKP LWSK Ilinden
SKT OPST Сиалкот
SKX UWPS Саранск
SKZ OPSK Sukkur
SLA SASA Salta
SLC KSLC Salt Lake City
SLD LZSL Sliač
SLE KSLE Salem
SLH NVSC Sola
SLI FLSW Solwesi
SLK KSLK Saranac Lake
SLL OOSA Salalah
SLM LESA Саламанка
SLN KSLN Salina
SLP MMSP Сан Луис Потоси
SLQ PASL Sleetmute
SLU TLPC Кастри
SLW MMIO Салтилло
SLX MBSY Salt Cay
SLY USDD Салехард
SLZ SBSL Сан-Луис
SMA LPAZ Vila do Porto
SMF KSMF Sacramento
SMK PAMK St Michael
SML MYLS Stella Maris
SMN KSMN Salmon
SMQ WAGS Sampit
SMR SKSM Santa Marta
SMS FMMS Vohilava
SMT SBSO Sorriso
SMW GMMA Smara
SMX KSMX Santa Maria
SNA KSNA Santa Ana
SNB YSNK Milikapiti
SNE GVSN Preguiça
SNN EINN Shannon
SNU MUSC Santa Clara
SNV SVSE Santa Elena de Uairén
SNW VYTD Thandwe
SNX OIIS Semnan
SOB LHSM Sármellék
SOC WAHQ Surakarta
SOD SDCO Сорокаба
SOF LBSF Софи
SOG ENSG Sogndal
SOJ ENSR Sørkjosen
SOM SVST El Tigre
SON NVSS Luganville
SOQ WASS Sorong
SOU EGHI Southampton
SOV PASO Seldovia
SOW KSOW Show Low
SOY EGER Stronsay
SPD VGSD Saidpur
SPI KSPI Springfield
SPP FNME Menongue
SPR MZSP San Pedro
SPS KSPS Wichita Falls
SPU LDSP Split
SPX HESX Al Jiza
SQD ZSSR Шангжао
SQG WIOS Sintang
SQJ ZSSM Sanming
SQL KSQL San Carlos
SRA SSZR Santa Rosa
SRE SLAL Иёлоти Сукре
SRG WAHS Семаранг
SRL - Mulegé
SRP ENSO Leirvik
SRT HUSO Soroti
SRV - Stony River
SRY OINZ Sari
SRZ SLET Santa Cruz
SSA SBSV Салвадор
SSG FGSL Malabo
SSH HESH Шарм-эш-Шейх
SSJ ENST Alstahaug
SST SAZL Santa Teresita
SSW - Friday Harbor
SSY FNBC Mbanza Congo
STC KSTC Saint Cloud
STD SVSO Santo Domingo
STG PAPB St George
STI MDST Santiago
STL KSTL St Louis
STM SBSN Santarém
STN EGSS Лондон
STR EDDS Штутгарт
STS KSTS Santa Rosa
STT TIST Шарлот Амали
STV VASU Сурат
STW URMT Ставрополь
STX TISX Christiansted
SUB WARR Сурабайа
SUF LICA Lamezia Terme
SUG RPMS Surigao City
SUI UGSS Sukhumi
SUJ LRSM Satu Mare
SUK UEBS Batagay-Alyta
SUR - Summer Beaver
SUV NFNA Nausori
SUX KSUX Sioux City
SUY UENS Suntar
SVA PASA Savoonga
SVB FMNS Sambava
SVC KSVC Silver City
SVD TVSA Кингстаун
SVG ENZV Stavanger
SVI SKSV San Vicente Del Caguán
SVJ ENSH Svolvær
SVL EFSA Savonlinna
SVO UUEE Москва
SVQ LEZL Seville
SVS PFSV Stevens Village
SVU NFNS Savusavu
SVX USSS Екатеринбург
SVZ SVSA San Antonio del Tachira
SWA ZGOW Цзеян
SWF KSWF Newburgh
SWL RPSV San Vicente
SWO KSWO Stillwater
SWQ WADS Sumbawa Besar
SWX FBSW Shakawe
SXB LFST Стразбур
SXM TNCM Sint Maarten
SXP - Nunam Iqua
SXR VISR Сринагар
SYD YSSY Сиднеи
SYM ZPSM Pu'er
SYO RJSY Shonai
SYQ MRPV Сан Хозе
SYR KSYR Syracuse
SYS UERS Saskylakh
SYU YWBS Sue Islet
SYX ZJSY Санья
SYZ OISS Шероз
SZA FNSO Soyo
SZB WMSA Subang
SZE HASM Semera
SZF LTFH Самсун
SZG LOWS Salzburg
SZH ZBSG Shuozhou
SZI UASZ Zaysan
SZK FASZ Skukuza
SZX ZGSZ Шэньчжэнь
SZY EPSY Szymany
SZZ EPSC Szczecin
TAB TTCP Scarborough
TAC RPVA Tacloban City
TAE RKTN Тегу
TAG RPSP Panglao
TAI OYTZ Таиз
TAK RJOT Takamatsu
TAL PATA Tanana
TAM MMTM Ciudad Madero
TAO ZSQD Циндао
TAP MMTP Tapachula
TAS UZTT Ташкент
TAT LZTT Poprad
TAY EETU Tartu
TAZ UTAT Daşoguz
TBB VVTH Туихоа
TBG AYTB Tabubil
TBJ DTKA Tabarka
TBN KTBN Fort Leonard Wood
TBO HTTB Tabora
TBP SPME Tumbes
TBS UGTB Тбилиси
TBT SBTT Tabatinga
TBU NFTF Нукуалофа
TBZ OITT Табрез
TCA YTNK Tennant Creek
TCB MYAT Treasure Cay
TCD SKRA Tarapacá
TCG ZWTC Tacheng
TCO SKCO Tumaco
TCP HETB Taba
TCQ SPTN Tacna
TCR VOTK Vagaikulam
TCT PPCT Takotna
TCZ ZPTC Баошань
TDD SLTR Trinidad
TDK UAAT Талдикорган
TDS AYSS Sasereme
TDX VTBO Laem Ngop
TEB KTEB Teterboro
TEE DABS Tébessi
TEK PAKA Tatitlek
TEN ZUTR Tongren
TEQ LTBU Чарлу
TER LPLA Praia da Vitória
TET FQTT Tete
TEX KTEX Telluride
TFF SBTF Tefé
TFI AYTU Tufi
TFN GCXO Tenerife
TFS GCTS Tenerife
TFU ZUTF Чэнду
TGD LYPG Падгорыца
TGG WMKN Kuala Terengganu
TGJ NWWA Tiga
TGK URRT Таганрог
TGM LRTM Recea
TGO ZBTL Tongliao
TGQ SWTS Tangará da Serra
TGR DAUK Touggourt
TGT HTTG Tanga
TGU MHTG Тегусигалпа
TGZ MMTG Tuxtla Gutiérrez
THD VVTX Тхан Хоа
THG YTNG Biloela
THL VYTL Tachileik
THN ESGT Trollhättan
THO BITN Þórshöfn
THQ ZLTS Тяньшуй
THR OIII Тегеран
THU BGTL Pituffik
THX UOTT Turukhansk
TIA LATI Rinas
TIE HATP Tippi
TIF OETF Таиф
TIH NTGC Tuherahera
TIJ MMTJ Тихуана
TIM WAYY Timika
TIN DAOF Tindouf
TIR VOTP Tirupati
TIV LYTV Тиват
TIW KTIW Tacoma
TIZ AYTA Tari
TJA SLTJ Tarija
TJG WAON Tanta-Tabalong
TJH RJBT Toyooka
TJK LTAW Такат
TJL SBTG Três Lagoas
TJM USTR Тюмень
TJQ WIKT Tanjung Pandan
TJU UTDK Куляб
TKD DGTK Sekondi-Takoradi
TKF KTRK Truckee
TKG WILL Бандар-Лампунг
TKJ PFTO Tok
TKM UIKG Taksimo
TKN RJKN Amagi
TKQ HTKA Kigoma
TKS RJOS Tokushima
TKU EFTU Turku
TKV NTGO Tatakoto
TLA PATE Teller
TLC MMTO Toluca
TLE FMST Toliara
TLH KTLH Tallahassee
TLL EETN Таллин
TLM DAON Zenata
TLQ ZWTL Turpan
TLT PALT Tuluksak
TLU SKTL Santiago de Tolú
TLV LLBG Тель-Авив
TLY UHWP Plastun
TMC WATK Radamata
TME SKTM Tame
TMF VRNT Thimarafushi
TMG WBKM Tomanggong
TMH WAKT Tanah Merah
TMI VNTR Tumling Tar
TMJ UZST Termez
TML DGLE Tamale
TMM FMMT Toamasina
TMR DAAT Tamanrasset
TMS FPST Сан-Тамэ
TMT SBTB Oriximiná
TMW YSTW Tamworth
TMX DAUT Timimoun
TNA ZSJN Дзинан
TNC PATC Tin City
TND MUTD Trinidad
TNE RJFG Tanegashima
TNG GMTT Тангер
TNH ZYTN Tonghua
TNK POKA Tununak
TNM SCRM Villa Las Estrellas
TNN RCNN Тайнань
TNR FMMI Антананариво
TOE DTTZ Tozeur
TOF UNTT Томск
TOG PATG Togiak Village
TOL KTOL Toledo
TOM GATB Timbuktu
TOS ENTC Tromsø
TOU NWWU Touho
TOW SBTD Toledo
TOY RJNT Toyama
TPA KTPA Tampa
TPE RCTP Тайбэй
TPI AYTI Tapini
TPJ VNTJ Taplejung
TPP SPST Tarapoto
TPQ MMEP Tepic
TPS LICT Trapani
TQO MMTL Tulum
TRA RORT Tarama
TRC MMTC Тореон
TRD ENVA Trondheim
TRF ENTO Осло
TRG NZTG Tauranga
TRI KTRI Blountville
TRK WAQQ Tarakan
TRN LIMF Турин
TRR VCCT Trincomalee
TRS LIPQ Триест
TRT WAFB Toraja
TRU SPRU Трухилло
TRV VOTV Тируванантапурам
TRW NGTA South Tarawa
TRZ VOTR Тиручирапали
TSA RCSS Тайбей
TSF LIPH Венеция
TSJ RJDT Tsushima
TSM KSKX Taos
TSN ZBTJ Тиендзин
TSR LRTR Timişoara
TST VTST Trang
TSV YBTL Townsville
TTA GMAT Tan Tan
TTE WAEE Ternate
TTJ RJOR Tottori
TTN KTTN Ewing Township
TTS FMNT Tsaratanana
TTT RCFN Taitung City
TTU GMTN Tétouan
TUA SETU Tulcán
TUC SANT San Miguel de Tucumán
TUG RPUT Tuguegarao City
TUI OETR Turaif
TUK OPTU Turbat
TUL KTUL Tulsa
TUN DTTA Тунис
TUO NZAP Taupo
TUP KTUP Tupelo
TUR SBTU Tucuruí
TUS KTUS Tucson
TUU OETB Табук
TVC KTVC Traverse City
TVF KTVF Thief River Falls
TVS ZBSN Тангшан
TVT UZTP Ташкент
TVU NFNM Matei
TVY VYDW Dawei
TWA - Twin Hills
TWC ZWTS Tumxuk
TWF KTWF Twin Falls
TWT RPMN Bongao
TWU WBKW Tawau
TXE WITK Takengon
TXK KTXK Texarkana
TXN ZSTX Huangshan
TYF ESST Torsby
TYL SPYL Talara
TYN ZBYN Тайюань
TYR KTYR Tyler
TZA MZBE Belize City
TZL LQTZ Dubrave Gornje
TZN MYAK Andros
TZX LTCG Трабзон
UAH NTMU Ua Huka
UAI WPDB Suai
UAP NTMP Ua Pou
UAQ SANU San Juan
UBA SBUR Uberaba
UBJ RJDC Ube
UBN ZMCK Улан-Батор
UBP VTUU Убонратчатхани
UCB ZBUC Ulanqab
UCT UUYH Ухта
UDI SBUL Уберландия
UDJ UKLU Uzhhorod
UDR VAUD Udaipur
UEL FQQL Quelimane
UEO ROKJ Kumejima
UET OPQT Квета
UFA UWUU Уфа
UGA ZMBN Bulgan
UGC UZNU Urgench
UGU WAYB Bilogai
UIB SKUI Quibdó
UIH VVPC Quy Nohn
UIN KUIN Quincy
UIO SEQM Кито
UIT - Jabor Jaluit Atoll
UJE - Ujae Atoll
UKB RJBE Кобе
UKE VEUK Bhawanipatna
UKG UEBT Ust-Kuyga
UKK UASK Ост-Каменогорск
UKX UITT Усть-Кут
ULG ZMUL Ölgii
ULH OEAO Al-Ula
ULK UERL Ленск
ULN ZMUB Улан-Батор
ULO ZMUG Ulaangom
ULU HUGU Gulu
ULV UWLL Ульяновск
ULY UWLW Cherdakly
ULZ ZMDN Uliastai
UME ESNU Umeå
UMS UEMU Ust-Maya
UMU SSUM Umuarama
UNA SBTC Una
UNG AYKI Kiunga
UNK PAUN Unalakleet
UNN VTSR Ranong
UOL WAFY Buol
UPG WAAA Макассар
UPN MMPN Uruapan
URA UARR Uralsk
URC ZWWW Урумчи
URE EEKE Kuressaare
URG SBUG Uruguaiana
URJ USHU Урай
URS UUOK Курск
URT VTSB Сурат-Тани
URY OEGT Gurayat
USA KJQF Concord
USH SAWH Ushuaia
USJ UAAL Usharal
USK UUYS Усинск
USM VTSM Na Thon
USN RKPU Ульсан
USR UEMT Ust-Nera
UST KSGJ St Augustine
USU RPVV Coron
UTH VTUD Удон Тани
UTN FAUP Upington
UTO PAIM Utopia Creek
UTP VTBU Rayong
UTT FAUT Mthatha
UUA UWKB Бугульма
UUD UIUU Улан-Удэ
UUS UHSS Южно-Сахалинск
UVE NWWV Ouvéa
UVF TLPL Vieux Fort
UVI SSUV União da Vitória
UYL HSNN Nyala
UYN ZLYL Yulin
UYU SLUY Quijarro
UZR UASU Urzhar
VAA EFVA Vaasa
VAI AYVN Vanimo
VAK PAVA Chevak
VAL SNVB Valença
VAM VRMV Maamigili
VAN LTCI Ван
VAO AGGV Suavanao
VAQ UNIW Vanavara
VAR LBWN Varna
VAS LTAR Сивас
VAW ENSS Vardø
VBS LIPO Montichiari
VBV NFVB Vanua Balavu
VBY ESSV Visby
VCA VVCT Кан Тхо
VCE LIPZ Венеция
VCL VVCA Tam Nghĩa
VCP SBKP Кампинас
VCS VVCS Con Dao
VCT KVCT Victoria
VDC SBVC Vitória da Conquista
VDH VVDH Dong Hoi
VDO VVVD Van Don
VDS ENVD Vadsø
VDZ PAVD Valdez
VEE PAVE Venetie
VEL KVEL Vernal
VEO UNIS Severo-Yeniseysk
VER MMVR Veracruz
VFA FVFA Victoria Falls
VGA VOBZ Виджаявада
VGD ULWW Вологда
VGO LEVX Виго
VHM ESNV Vilhelmina
VHV UENI Verkhnevilyuisk
VIE LOWW Вена
VIG SVVG El Vigía
VII VVVH Вин
VIJ TUPW Spanish Town
VIL GMMH Dakhla
VIT LEVT Alava
VIX SBVT Vitória
VJB FQXA Xai-Xai
VKG VVRG Ратьзя
VKO UUWW Москва
VKT UUYW Воркута
VLC LEVC Валенси
VLD KVLD Valdosta
VLI NVVV Порт Вила
VLL LEVD Вальядолид
VLN SVVA Валенс
VLV SVVL Valera
VMU AYBA Baimuru
VNO EYVI Вильнюс
VNS VEBN Варанаси
VNX FQVL Vilanculo
VOG URWW Волгоград
VOL LGBL Nea Anchialos
VOZ UUOO Воронеж
VPE FNGI Ngiva
VPN BIVO Vopnafjörður
VPS KVPS Valparaiso
VPY FQCH Chimoio
VQS TJVQ Vieques
VRA MUVR Matanzas
VRB KVRB Vero Beach
VRC RPUV Virac
VRL LPVR Vila Real
VRN LIPX Caselle
VSA MMVA Villahermosa
VSE LPVZ Viseu
VSV VISV Shravasti
VTE VLVT Вентян
VTU MUVT Las Tunas
VTZ VOVZ Визагапатнам
VUP SKVP Valledupar
VUS ULWU Великий Устюг
VVC SKVV Villavicencio
VVI SLVR Santa Cruz
VVO UHWW Владивосток
VVZ DAAP Illizi
VXC FQLC Lichinga
VXE GVSV São Pedro
VXO ESMX Växjö
VYI UENW Vilyuisk
WAA PAIW Wales
WAE OEWD Wadi Al Dawasir
WAG NZWU Wanganui
WAW EPWA Варшава
WBB - Stebbins
WBM AYWD Wapenamanda
WBQ PAWB Beaver
WDH FYWH Виндхук
WDN - Eastsound
WDS ZHSY Шиянь
WEF ZSWF Вейфан
WEH ZSWH Вэйхай
WEI YBWP Weipa
WGA YSWG Forest Hill
WGN ZGSY Shaoyang
WHA ZSWA Вуху
WHK NZWK Whakatāne
WIC EGPC Wick
WIL HKNW Найроби
WJR HKWJ Wajir
WJU RKNW Wonju
WKA NZWF Wanaka
WKJ RJCW Wakkanai
WKK - Aleknagik
WLG NZWN Велингтон
WLH NVSW Walaha
WLK PASK Selawik
WMI EPMO Варшава
WMN FMNR Maroantsetra
WMO PAWM White Mountain
WMT ZUMT Цзуньи
WMX WAVV Wamena
WNA PANA Napakiak
WNH ZPWS Wenshan
WNN - Wunnumin Lake
WNP RPUN Naga
WNR YWDH Windorah
WNS OPNH Nawabashah
WNZ ZSWZ Веньчжоу
WOL YSHL Albion Park Rail
WOS ZKWS Wonsan
WRE NZWR Whangarei
WRG PAWG Wrangell
WRO EPWR Вроцлав
WSI YSWS Сиднеи
WSK ZUWS Wushan
WSN PFWS South Naknek
WST KWST Westerly
WSZ NZWS Westport
WTA FMMU Tambohorano
WTB YBWW Toowoomba
WTE - Wotje
WTK PAWN Noatak
WTL - Tuntutuliak
WUA ZBUH Wuhai
WUH ZHHH Вухан
WUS ZSWY Wuyishan
WUT ZBXZ Xinzhou
WUU HSWW Wau
WUX ZSWX Вуси
WUZ ZGWZ Tangbu
WVB FYWB Walvis Bay
WWK AYWK Wewak
WWT PAEW Mertarvik
WXN ZUWX Ванжоу
WYA YWHA Whyalla
WYS KWYS West Yellowstone
XAI ZHXY Цзинань
XAP SBCH Chapecó
XBE - Bearskin Lake
XBJ OIMB Birjand
XCH YPXM Флаинг Фиш Коув
XCR LFOK Chalons en Champagne
XFN ZHXF Сянъян
XGR CYLU Kangiqsualujjuaq
XIC ZUXC Liangshan
XIL ZBXH Xilinhot
XIY ZLXY Сиань
XKH VLXK Xieng Khouang
XKS CYAQ Kasabonika
XLB CZWH Lac Brochet
XMN ZSAM Сямень
XMS SEMC Macas
XNN ZLXN Haidong
XPK CZFG Pukatawagan
XPL MHPR Palmerola
XQP MRQP Quepos
XQU - Qualicum Beach
XRY LEJR Херез де ла Фронтера
XSC MBSC South Caicos
XSI CZSN South Indian Lake
XSP WSSL Seletar
XTG YTGM Thargomindah
XTL CYBQ Tadoule Lake
XUZ ZSXZ Сюйчжоу
XWA KXWA Williston
XYA AGGY Yandina
YAA - Anahim Lake
YAB CYAB Arctic Bay
YAC CYAC Cat Lake
YAG CYAG Fort Frances
YAK PAYA Yakutat
YAL CYAL Alert Bay
YAM CYAM Sault Ste Marie
YAT CYAT Attawapiskat
YAX - Angling Lake
YAY CYAY St. Anthony
YAZ CYAZ Tofino
YBB CYBB Kugaaruk
YBC CYBC Baie-Comeau
YBE CYBE Uranium City
YBG CYBG Saguenay
YBI - Black Tickle
YBK CYBK Baker Lake
YBL CYBL Campbell River
YBP ZUYB Ибин
YBR CYBR Brandon
YBT CYBT Brochet
YBV CYBV Berens River
YBX CYBX Blanc-Sablon
YBY CYBF Bonnyville
YCB CYCB Cambridge Bay
YCD CYCD Nanaimo
YCG CYCG Castlegar
YCK CYVL Colville Lake
YCL CYCL Charlo
YCM CYSN Niagara-on-the-Lake
YCO CYCO Kugluktuk
YCR CYCR Cross Lake
YCS CYCS Chesterfield Inlet
YCU ZBYC Юньчэн
YCY CYCY Clyde River
YDA CYDA Dawson City
YDF CYDF Deer Lake
YDL CYDL Dease Lake
YDN CYDN Dauphin
YDP CYDP Nain
YDV CZTA Bloodvein River
YEG CYEG Едмонтон
YEI LTBR Yenişehir
YEK CYEK Arviat
YER CYER Fort Severn
YEV CYEV Inuvik
YFA CYFA Fort Albany
YFB CYFB Iqaluit
YFC CYFC Fredericton
YFH CYFH Fort Hope
YFJ CYWE Wekweètì
YFO CYFO Flin Flon
YFS CYFS Fort Simpson
YFX - St. Lewis
YGH CYGH Fort Good Hope
YGJ RJOH Yonago
YGL CYGL La Grande Rivière
YGO CYGO Gods Lake Narrows
YGP CYGP Gaspé
YGR CYGR Les Îles-de-la-Madeleine
YGT CYGT Igloolik
YGV CYGV Havre-Saint-Pierre
YGW CYGW Kuujjuarapik
YGX CYGX Gillam
YGZ CYGZ Grise Fiord
YHA - Port Hope Simpson
YHG - Charlottetown
YHI CYHI Ulukhaktok
YHK CYHK Gjoa Haven
YHM CYHM Hamilton
YHO CYHO Hopedale
YHP CYHP Poplar Hill
YHR CYHR Chevery
YHU CYHU Монреаль
YHY CYHY Hay River
YHZ CYHZ Halifax
YIA WAHI Yogyakarta
YIC ZSYC Ичунь
YIE ZBES Arxan
YIF CYIF St-Augustin
YIH ZHYC Ичан
YIK CYIK Ivujivik
YIN ZWYN Ili
YIO CYIO Pond Inlet
YJT CYJT Stephenville
YKA CYKA Kamloops
YKF CYKF Breslau
YKG CYAS Kangirsuk
YKH ZYYK Yingkou
YKL CYKL Schefferville
YKM KYKM Yakima
YKO LTCW Hakkari
YKQ CYKQ Waskaganish
YKS UEEE Якутск
YKU - Chisasibi
YLC CYLC Kimmirut
YLE - Whatì
YLH CYLH Lansdowne House
YLK CYLS Barrie
YLL CYLL Lloydminster
YLW CYLW Kelowna
YLX ZGYL Юйлинь
YMH CYMH Mary's Harbour
YMM CYMM Fort McMurray
YMN CYFT Makkovik
YMO CYMO Moosonee
YMP - Port McNeill
YMS SPMS Yurimaguas
YMT CYMT Chibougamau
YMX CYMX Монреаль
YNA CYNA Natashquan
YNB OEYN Yanbu
YNC CYNC Wemindji
YND CYND Gatineau
YNE CYNE Norway House
YNJ ZYYJ Yanji
YNL CYNL Points North Landing
YNO - North Spirit Lake
YNP - Natuashish
YNS CYHH Nemiscau
YNT ZSYT Янтай
YNY RKNY Gonghang-ro
YNZ ZSYN Йенчън
YOC CYOC Old Crow
YOG CYKP Ogoki Post
YOH CYOH Oxford House
YOJ CYOJ High Level
YOL DNYO Yola
YON VQTY Yongphulla
YOW CYOW Атава
YPA CYPA Prince Albert
YPC CYPC Paulatuk
YPE CYPE Peace River
YPH CYPH Inukjuak
YPJ CYLA Aupaluk
YPL CYPL Pickle Lake
YPM CYPM Pikangikum
YPN CYPN Port-Menier
YPO CYPO Peawanuck
YPQ CYPQ Peterborough
YPR CYPR Prince Rupert
YPW CYPW Powell River
YPX CYPX Puvirnituq
YPY CYPY Fort Chipewyan
YPZ CYPZ Burns Lake
YQA CYQA Gravenhurst
YQB CYQB Quebec
YQC CYHA Quaqtaq
YQD CYQD The Pas
YQG CYQG Windsor
YQH CYQH Watson Lake
YQK CYQK Kenora
YQL CYQL Lethbridge
YQM CYQM Moncton
YQN CYQN Nakina
YQQ CYQQ Comox
YQR CYQR Regina
YQT CYQT Thunder Bay
YQU CYQU Grande Prairie
YQX CYQX Gander
YQY CYQY Sydney
YQZ CYQZ Quesnel
YRA CYRA Gamètì
YRB CYRB Resolute Bay
YRF CYCA Cartwright
YRG - Rigolet
YRJ CYRJ Roberval
YRL CYRL Red Lake
YRO CYRO Атава
YRS CYRS Red Sucker Lake
YRT CYRT Rankin Inlet
YSB CYSB Sudbury
YSF CYSF Stony Rapids
YSG CYLK Lutselk'e
YSJ CYSJ Saint John
YSK CYSK Sanikiluaq
YSL CYSL Saint-Léonard
YSM CYSM Fort Smith
YSO - Postville
YST CYST St. Theresa Point
YSY CYSY Sachs Harbour
YTE CYTE Kinngait
YTH CYTH Thompson
YTL CYTL Big Trout Lake
YTQ CYTQ Tasiujaq
YTS CYTS Timmins
YTW ZWYT Hotan
YTY ZSYA Янджоу
YTZ CYTZ Торонто
YUD CYMU Umiujaq
YUL CYUL Монреаль
YUM KNYL Yuma
YUS ZLYS Yushu
YUT CYUT Repulse Bay
YUX CYUX Sanirajak
YUY CYUY Rouyn-Noranda
YVB CYVB Bonaventure
YVC CYVC La Ronge
YVM CYVM Qikiqtarjuaq
YVO CYVO Val-d'Or
YVP CYVP Kuujjuaq
YVQ CYVQ Norman Wells
YVR CYVR Ванкувер
YVV CYVV Wiarton
YVZ CYVZ Deer Lake
YWB CYKG Kangiqsujuaq
YWG CYWG Винипег
YWJ CYWJ Déline
YWK CYWK Wabush
YWL CYWL Williams Lake
YWM - Williams Harbour
YWP CYWP Webequie
YXC CYXC Cranbrook
YXE CYXE Saskatoon
YXH CYXH Medicine Hat
YXJ CYXJ Fort Saint John
YXK CYXK Rimouski
YXL CYXL Sioux Lookout
YXN CYXN Whale Cove
YXP CYXP Pangnirtung
YXS CYXS Prince George
YXT CYXT Terrace
YXU CYXU Лондон
YXX CYXX Abbotsford
YXY CYXY Whitehorse
YYA ZGYY Юэян
YYB CYYB North Bay
YYC CYYC Калгари
YYD CYYD Smithers
YYE CYYE Fort Nelson
YYF CYYF Penticton
YYG CYYG Charlottetown
YYH CYYH Taloyoak
YYJ CYYJ Victoria
YYL CYYL Lynn Lake
YYQ CYYQ Churchill
YYR CYYR Goose Bay
YYT CYYT St. John's
YYY CYYY Mont-Joli
YYZ CYYZ Торонто
YZF CYZF Yellowknife
YZG CYZG Salluit
YZP CYZP Sandspit
YZS CYZS Coral Harbour
YZT CYZT Port Hardy
YZU CYZU Whitecourt
YZV CYZV Sept-Îles
YZY ZLZY Zhangye
YZZ - Trail
ZAD LDZD Zadar
ZAG LDZA Velika Gorica
ZAH OIZH Zahedan
ZAL SCVD Valdivia
ZAM RPMZ Замбоанга
ZAZ LEZG Сарагоса
ZBF CZBF South Tetagouche
ZBR OIZC Konarak
ZCL MMZC Zacatecas
ZCO SCQP Temuco
ZEL CBBC Bella Bella
ZEM CZEM Eastmain River
ZFD CZFD Fond-du-Lac
ZFL ZWZS Zhaosu
ZFM CZFM Fort Mcpherson
ZFN CZFN Tulita
ZGI CZGI Gods River
ZGS - Le Golfe-du-Saint-Laurent
ZHA ZGZJ Чжаньцзян
ZHY ZLZW Чжунвэй
ZIA UUBW Москва
ZIG GOGG Ziguinchor
ZIH MMZH Ixtapa
ZIX UEVV Zhigansk
ZKE CZKE Kashechewan
ZKP UESU Zyryanka
ZLO MMZO Manzanillo
ZLT - La Tabatière
ZMT CZMT Masset
ZND DRZR Zinder
ZNE YNWN Newman
ZNZ HTZA Занзибар
ZOS SCJO Osorno
ZPB CZPB Sachigo Lake
ZPC SCPC Pucon
ZQN NZQN Queenstown
ZQZ ZBZJ Джандзякоу
ZRH LSZH Цюрих
ZRJ CZRJ Round Lake
ZSA MYSM San Salvador
ZSE FMEP Saint-Pierre
ZSJ CZSJ Sandy Lake
ZTB - Tête-à-la-Baleine
ZTH LGZA Zakynthos
ZTM CZTM Shamattawa
ZUH ZGSD Джухай
ZUM CZUM Churchill Falls
ZWL CZWL Wollaston Lake
ZYI ZUZY Цзуньи
ZYL VGSY Sylhet
""".splitlines():
    _iata, _icao, _city = _row.split(" ", 2)
    AIRFIELDS[_iata] = _city
    if _icao != "-":
        AIRFIELDS[_icao] = _city

# Городские коды агломераций и прежние обозначения.
AIRFIELDS.update({"LON":"Лондон", "NYC":"Нью-Йорк", "PAR":"Париж", "MIL":"Милан", "ROM":"Рим",
                  "TYO":"Токио", "SEL":"Сеул", "YTO":"Торонто", "CHI":"Чикаго",
                  "WAS":"Вашингтон", "BUE":"Буэнос-Айрес", "RIO":"Рио-де-Жанейро",
                  "MOW":"Москва", "OSA":"Осака", "BJS":"Пекин", "KIV":"Кишинёв",
                  "FRU":"Бишкек", "TSE":"Астана"})
