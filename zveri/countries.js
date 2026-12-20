// Страны: ключ — ISO-номер страны на карте (для трёх спорных территорий — их название на карте).
// Значение: [русское название, [животные]]
{
const P = {
  euro:["hedgehog","redfox","badger","boar","reddeer","roedeer","redsquirrel","otter","robin","eagleowl"],
  bearwolf:["brownbear","wolf"],
  alps:["chamois","ibex","marmot","goldeneagle"],
  nordic:["moose","reindeer","brownbear","wolf","lynx","redfox","eurbeaver","otter","redsquirrel","eagleowl","arcticfox"],
  amaz:["jaguar","capybara","sloth","toucan","anaconda","piranha","anteater","armadillo","riverdolphin","harpy","dartfrog","macaw","howler","cougar"],
  andes:["llama","vicuna","condor","guanaco"],
  southsa:["rhea","guanaco","magpenguin","armadillo","cougar"],
  cam:["jaguar","quetzal","sloth","toucan","howler","iguana","macaw","coati","cougar"],
  nafr:["camel","fennec","sandcat","jerboa","scorpion","gazelle","hornviper","caracal","hyena"],
  sahel:["camel","fennec","gazelle","jerboa","hyena","hornviper"],
  arab:["camel","oryx","falcon","sandcat","jerboa","scorpion","caracal"],
  levant:["hyena","hyrax","boar","caracal","nubianibex","scorpion"],
  eaf:["lion","elephant_af","giraffe","zebra","cheetah","hippo","wildebeest","hyena_sp","leopard","ostrich","crocodile","warthog"],
  saf:["lion","elephant_af","giraffe","zebra","cheetah","hippo","rhino_af","leopard","warthog","ostrich","hyena_sp","wildebeest","crocodile"],
  waf:["chimp","hippo","crocodile","leopard","pangolin","warthog","greyparrot","mongoose"],
  caf:["gorilla","chimp","elephant_af","leopard","pangolin","greyparrot","hippo","crocodile"],
  sea:["elephant_as","sunbear","gibbon","cobra","python","binturong","hornbill","leopard"],
  casia:["snowleopard","manul","goldeneagle","wolf","jerboa"],
  cauc:["brownbear","wolf","lynx","boar","goldeneagle","leopard","chamois"]
};
const L = (...parts) => [...new Set(parts.flat())];
window.COUNTRIES = {
  // ----- Северная Америка -----
  "840":["США",L("bison","baldeagle","raccoon","alligator","coyote","cougar","skunk","opossum","prairiedog","hummingbird","monarch","brownbear","moose","wolf","beaver","polarbear")],
  "124":["Канада",L("moose","beaver","polarbear","raccoon","wolf","narwhal","brownbear","bison","cougar","skunk","snowyowl","walrus","arcticfox","baldeagle","monarch")],
  "304":["Гренландия",L("polarbear","narwhal","walrus","arcticfox","snowyowl","reindeer")],
  "484":["Мексика",L("jaguar","axolotl","coyote","goldeneagle","monarch","howler","iguana","macaw","coati","cougar","quetzal","hummingbird","loggerhead")],
  "320":["Гватемала",L(P.cam)], "084":["Белиз",L(P.cam,"loggerhead")], "340":["Гондурас",L(P.cam)], "222":["Сальвадор",L("iguana","coati","howler","cougar")],
  "558":["Никарагуа",L(P.cam)], "188":["Коста-Рика",L(P.cam,"dartfrog","loggerhead")], "591":["Панама",L(P.cam,"dartfrog","harpy","anteater")],
  "192":["Куба",L("iguana","flamingo","hummingbird","loggerhead")], "332":["Гаити",L("iguana","flamingo","loggerhead")], "214":["Доминиканская Республика",L("iguana","flamingo","loggerhead")],
  "388":["Ямайка",L("iguana","hummingbird","loggerhead")], "044":["Багамы",L("flamingo","iguana","loggerhead")], "630":["Пуэрто-Рико",L("iguana","hummingbird","loggerhead")],
  "780":["Тринидад и Тобаго",L("howler","iguana","macaw","hummingbird","loggerhead")],
  // ----- Южная Америка -----
  "076":["Бразилия",L(P.amaz,"manedwolf","rhea")],
  "170":["Колумбия",L(P.amaz,"condor","llama")], "862":["Венесуэла",L(P.amaz)], "328":["Гайана",L(P.amaz)], "740":["Суринам",L(P.amaz,"loggerhead")],
  "604":["Перу",L(P.amaz,P.andes)], "218":["Эквадор",L("tortoise",P.amaz,"condor","llama","vicuna")], "068":["Боливия",L(P.amaz,P.andes,"manedwolf","rhea")],
  "152":["Чили",L(P.andes,"magpenguin","cougar")], "032":["Аргентина",L(P.southsa,P.andes,"capybara","manedwolf","jaguar")],
  "600":["Парагвай",L("capybara","jaguar","anteater","armadillo","manedwolf","rhea","piranha","anaconda")], "858":["Уругвай",L("capybara","rhea","armadillo","magpenguin")],
  "238":["Фолклендские острова",L("magpenguin","leopardseal")],
  // ----- Европа -----
  "826":["Великобритания",L("hedgehog","redfox","badger","reddeer","roedeer","redsquirrel","otter","robin","puffin","goldeneagle")],
  "372":["Ирландия",L("hedgehog","redfox","badger","reddeer","otter","robin","puffin")],
  "250":["Франция",L(P.euro,P.alps,"flamingo","firesalamander","stork")], "056":["Бельгия",L(P.euro,"stork")], "528":["Нидерланды",L(P.euro,"stork")], "442":["Люксембург",L(P.euro,"firesalamander")],
  "276":["Германия",L(P.euro,"stork","lynx","firesalamander","marmot")], "208":["Дания",L(P.euro,"stork")],
  "756":["Швейцария",L(P.euro,P.alps,"lynx","firesalamander")], "040":["Австрия",L(P.euro,P.alps,"firesalamander")], "380":["Италия",L(P.euro,P.alps,P.bearwolf,"flamingo","loggerhead","firesalamander")],
  "724":["Испания",L("iblynx",P.euro,P.bearwolf,"flamingo","stork","goldeneagle","firesalamander")], "620":["Португалия",L("iblynx",P.euro,"stork","wolf")],
  "300":["Греция",L(P.euro,P.bearwolf,"loggerhead","flamingo","chamois")], "196":["Кипр",L("loggerhead","flamingo")], "N. Cyprus":["Северный Кипр",L("loggerhead","flamingo")],
  "616":["Польша",L("zubr",P.euro,P.bearwolf,"stork","lynx","eurbeaver")], "203":["Чехия",L(P.euro,"stork","lynx","firesalamander")], "703":["Словакия",L(P.euro,P.bearwolf,"lynx","stork","chamois","zubr")],
  "348":["Венгрия",L(P.euro,"stork")], "705":["Словения",L(P.euro,P.bearwolf,P.alps,"lynx","firesalamander")], "191":["Хорватия",L(P.euro,P.bearwolf,"lynx","stork","loggerhead")],
  "070":["Босния и Герцеговина",L(P.euro,P.bearwolf,"chamois")], "688":["Сербия",L(P.euro,P.bearwolf,"stork")], "499":["Черногория",L(P.euro,P.bearwolf,"chamois")],
  "Kosovo":["Косово",L(P.euro,P.bearwolf)], "008":["Албания",L(P.euro,P.bearwolf,"loggerhead")], "807":["Северная Македония",L(P.euro,P.bearwolf,"chamois")],
  "100":["Болгария",L(P.euro,P.bearwolf,"stork")], "642":["Румыния",L(P.euro,P.bearwolf,"lynx","stork","zubr","chamois")], "498":["Молдавия",L(P.euro,"stork","wolf")],
  "804":["Украина",L(P.euro,"stork","wolf","zubr","eurbeaver","lynx")], "112":["Беларусь",L("zubr",P.euro,P.bearwolf,"stork","lynx","eurbeaver","moose")],
  "440":["Литва",L(P.euro,"stork","wolf","lynx","zubr","eurbeaver","moose")], "428":["Латвия",L(P.euro,P.bearwolf,"stork","lynx","eurbeaver","moose")], "233":["Эстония",L(P.euro,P.bearwolf,"lynx","eurbeaver","moose","stork")],
  "246":["Финляндия",L(P.nordic,"snowyowl")], "752":["Швеция",L(P.nordic,"snowyowl")], "578":["Норвегия",L(P.nordic,"puffin","polarbear","walrus","snowyowl")],
  "352":["Исландия",L("puffin","arcticfox","snowyowl")],
  // ----- Россия, Кавказ, Центральная Азия -----
  "643":["Россия",L("brownbear","wolf","redfox","amurtiger","amurleopard","polarbear","sable","lynx","moose","reindeer","walrus","arcticfox","saiga","manul","snowyowl","eurbeaver","hedgehog","redsquirrel","snowleopard","boar","eagleowl","crane","sika","tanuki","mandarinduck","bobak")],
  "268":["Грузия",L(P.cauc)], "051":["Армения",L(P.cauc)], "031":["Азербайджан",L(P.cauc,"flamingo")],
  "398":["Казахстан",L("saiga",P.casia,"bobak","bactrian","caracal")], "860":["Узбекистан",L("saiga",P.casia,"markhor","caracal")], "795":["Туркменистан",L(P.casia,"caracal","sandcat","camel")],
  "417":["Киргизия",L(P.casia,"yak")], "762":["Таджикистан",L(P.casia,"markhor","yak")],
  "496":["Монголия",L("przewalski","snowleopard","manul","bactrian","saiga","wolf","goldeneagle","jerboa","yak")],
  "004":["Афганистан",L("snowleopard","markhor","wolf","caracal","leopard")],
  // ----- Ближний Восток -----
  "792":["Турция",L("brownbear","wolf","boar","loggerhead","flamingo","caracal","hyena","stork")],
  "364":["Иран",L("cheetah_as","leopard","brownbear","wolf","caracal","hyena","flamingo","goldeneagle","sandcat")],
  "422":["Ливан",L("hyena","hyrax","boar","wolf","stork")], "760":["Сирия",L(P.levant,"wolf")], "376":["Израиль",L(P.levant,"gazelle")], "275":["Палестина",L("hyena","hyrax","boar","gazelle")],
  "400":["Иордания",L(P.levant,"camel","oryx")], "368":["Ирак",L("camel","hyena","jerboa","gazelle","falcon","boar")], "414":["Кувейт",L("camel","jerboa","falcon","scorpion")],
  "682":["Саудовская Аравия",L(P.arab,"nubianibex","hyena")], "784":["ОАЭ",L(P.arab,"flamingo")], "512":["Оман",L(P.arab,"nubianibex","hyena","loggerhead")], "634":["Катар",L(P.arab)], "887":["Йемен",L(P.arab,"nubianibex","hyena")],
  // ----- Северная Африка и Сахель -----
  "818":["Египет",L(P.nafr,"crocodile","nubianibex")], "434":["Ливия",L(P.nafr)], "788":["Тунис",L(P.nafr,"flamingo")], "012":["Алжир",L(P.nafr)], "504":["Марокко",L(P.nafr,"stork")],
  "732":["Западная Сахара",L("camel","fennec","jerboa","scorpion","gazelle")],
  "478":["Мавритания",L(P.sahel)], "466":["Мали",L(P.sahel,"hippo","elephant_af")], "562":["Нигер",L(P.sahel,"ostrich","giraffe")], "148":["Чад",L(P.sahel,"ostrich","elephant_af")],
  "729":["Судан",L(P.sahel,"ostrich","crocodile","hippo")],
  // ----- Восточная Африка -----
  "404":["Кения",L(P.eaf,"rhino_af","flamingo")], "834":["Танзания",L(P.eaf,"chimp","wilddog","flamingo")],
  "800":["Уганда",L("gorilla","chimp","shoebill",P.eaf)], "646":["Руанда",L("gorilla","chimp","hippo","crocodile","shoebill","giraffe","zebra","lion")], "108":["Бурунди",L("hippo","crocodile","chimp")],
  "728":["Южный Судан",L("elephant_af","giraffe","hippo","crocodile","lion","shoebill","leopard")],
  "231":["Эфиопия",L("lion","hyena_sp","leopard","ostrich","crocodile","hippo","caracal","flamingo","gazelle")],
  "706":["Сомали",L("camel","ostrich","hyena_sp","caracal","gazelle","warthog","cheetah")], "Somaliland":["Сомалиленд",L("camel","ostrich","hyena_sp","caracal","gazelle")],
  "262":["Джибути",L("camel","ostrich","hyena_sp","gazelle")], "232":["Эритрея",L("camel","ostrich","hyena_sp","gazelle")],
  // ----- Южная Африка -----
  "710":["ЮАР",L(P.saf,"meerkat","wilddog","afpenguin","caracal","pangolin","mongoose")], "516":["Намибия",L(P.saf,"meerkat","afpenguin","caracal")],
  "072":["Ботсвана",L(P.saf,"meerkat","wilddog")], "716":["Зимбабве",L(P.saf,"wilddog","pangolin")], "894":["Замбия",L(P.saf,"wilddog","pangolin")],
  "508":["Мозамбик",L("elephant_af","lion","hippo","crocodile","leopard","zebra","pangolin","loggerhead")], "024":["Ангола",L("elephant_af","lion","giraffe","zebra","hippo","crocodile","leopard","pangolin")],
  "454":["Малави",L("elephant_af","hippo","crocodile","lion","leopard","zebra")], "426":["Лесото",L("caracal","hyrax","mongoose")], "748":["Эсватини",L("rhino_af","elephant_af","lion","hippo","giraffe","zebra","crocodile")],
  // ----- Западная и Центральная Африка -----
  "686":["Сенегал",L(P.waf,"lion","elephant_af")], "270":["Гамбия",L("hippo","crocodile","warthog","mongoose")], "624":["Гвинея-Бисау",L(P.waf)], "324":["Гвинея",L(P.waf)],
  "694":["Сьерра-Леоне",L(P.waf)], "430":["Либерия",L(P.waf,"elephant_af")], "384":["Кот-д'Ивуар",L(P.waf,"elephant_af")], "288":["Гана",L(P.waf,"elephant_af")],
  "768":["Того",L(P.waf)], "204":["Бенин",L(P.waf,"elephant_af","lion")], "566":["Нигерия",L(P.waf,"elephant_af","gorilla")], "854":["Буркина-Фасо",L("elephant_af","lion","hippo","crocodile","warthog","hyena_sp")],
  "120":["Камерун",L(P.caf,"mandrill","lion")], "140":["ЦАР",L(P.caf,"lion")], "178":["Республика Конго",L(P.caf,"mandrill")], "180":["ДР Конго",L("okapi","bonobo",P.caf,"giraffe")],
  "266":["Габон",L(P.caf,"mandrill")], "226":["Экваториальная Гвинея",L(P.caf,"mandrill")],
  "450":["Мадагаскар",L("lemur","fossa","ayeaye","chameleon")],
  // ----- Южная Азия -----
  "356":["Индия",L("bengaltiger","elephant_as","peacock","cobra","redpanda","snowleopard","rhino_in","gharial","slothbear","leopard","mongoose","yak","flamingo")],
  "524":["Непал",L("redpanda","snowleopard","yak","bengaltiger","rhino_in","gharial","elephant_as","slothbear","leopard")],
  "064":["Бутан",L("takin","redpanda","snowleopard","bengaltiger","yak","elephant_as","leopard")],
  "050":["Бангладеш",L("bengaltiger","elephant_as","cobra","mongoose")], "586":["Пакистан",L("markhor","snowleopard","leopard","caracal","mongoose","peacock")],
  "144":["Шри-Ланка",L("elephant_as","leopard","slothbear","peacock","mongoose")],
  // ----- Восточная Азия -----
  "156":["Китай",L("panda","redpanda","snowleopard","yak","bactrian","amurtiger","snubmonkey","crane","giantsalamander","mandarinduck","sika","tanuki","takin","elephant_as","amurleopard","cobra")],
  "158":["Тайвань",L("pangolin","sika","mandarinduck")], "392":["Япония",L("macaque","redfox","tanuki","sika","crane","mandarinduck","brownbear")],
  "408":["КНДР",L("tanuki","sika","mandarinduck","crane","boar","roedeer")], "410":["Южная Корея",L("tanuki","mandarinduck","crane","boar","roedeer")],
  // ----- Юго-Восточная Азия -----
  "360":["Индонезия",L("orangutan","komodo","tiger_sea","elephant_as","tapir","sunbear","gibbon","hornbill","proboscis","tarsier","binturong","python","saltie","birdparadise","treekangaroo","cassowary")],
  "458":["Малайзия",L("orangutan","tiger_sea","elephant_as","tapir","sunbear","gibbon","hornbill","proboscis","binturong","python","cobra","saltie")],
  "096":["Бруней",L("proboscis","orangutan","hornbill","sunbear","python")],
  "764":["Таиланд",L(P.sea,"tiger_sea","tapir")], "104":["Мьянма",L(P.sea,"tiger_sea","redpanda")], "418":["Лаос",L(P.sea,"pangolin")], "116":["Камбоджа",L(P.sea,"pangolin")], "704":["Вьетнам",L(P.sea,"pangolin")],
  "608":["Филиппины",L("tarsier","phileagle","python","saltie","binturong")], "626":["Восточный Тимор",L("saltie","loggerhead")],
  // ----- Океания -----
  "036":["Австралия",L("kangaroo","koala","platypus","wombat","emu","devil","echidna","kookaburra","dingo","saltie","cassowary","cockatoo","quokka")],
  "554":["Новая Зеландия",L("kiwi","kea","kakapo","tuatara")], "598":["Папуа — Новая Гвинея",L("birdparadise","treekangaroo","cassowary","echidna","saltie","cockatoo")],
  "540":["Новая Каледония",L("kagu","loggerhead")], "242":["Фиджи",L("loggerhead")], "548":["Вануату",L("saltie","loggerhead")], "090":["Соломоновы Острова",L("saltie","loggerhead")],
  // ----- Антарктика -----
  "010":["Антарктида",L("empenguin","adelie","weddell","leopardseal")], "260":["Французские Южные территории",L("leopardseal")]
};
}
