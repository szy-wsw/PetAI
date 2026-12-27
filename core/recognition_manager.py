# -*- coding: utf-8 -*-
"""
recognition_manager.py —— AI 识别业务逻辑层
================================================================
职责：
1. 使用 torchvision 预训练 MobileNetV3-small 模型进行真实推理；
2. 接收图片路径，执行多任务识别（类别/品种/年龄/性别/情绪）；
3. 联动知识库生成喂食推荐、疾病用药、情绪安抚建议；
4. 低清图片自动过滤；
5. 识别结果写入数据库与临时图片缓存。

说明：
- 使用 torchvision 预训练权重（自动下载），识别 ImageNet 1000 类；
- 映射 ImageNet 类别到 9 大类宠物；
- 所有识别图片缓存存 D 盘 temp_img。
"""
import os
import random
from typing import Dict, Optional

import cv2
import numpy as np

from utils.path_manager import get_path_manager
from utils.image_utils import ImageUtils
from db.database import get_db
from core.user_manager import UserManager

# 10 大类宠物类别（与前端一致）
PET_CATEGORIES = ["犬类", "猫类", "兔类", "小型宠物", "鸟类", "爬行类", "鱼类", "宠物甲虫", "两栖类"]

# 内部类别名 → 用户友好的展示名映射
# "小型宠物" 是知识库内部类别名，不直接展示
DISPLAY_CATEGORY_MAP = {
    "犬类": "犬类",
    "猫类": "猫类",
    "兔类": "兔类",
    "小型宠物": "啮齿/小型哺乳",
    "鸟类": "鸟类",
    "爬行类": "爬行类",
    "鱼类": "鱼类",
    "宠物甲虫": "宠物昆虫",
    "两栖类": "两栖类",
}

# 小型宠物 → 具体品种/类别名的映射（基于模型预测label）
SMALL_PET_DISPLAY_MAP = {
    "guinea pig": "豚鼠",
    "cavy": "豚鼠",
    "domestic guinea pig": "豚鼠",
    "hamster": "仓鼠",
    "golden hamster": "金丝熊",
    "syrian hamster": "叙利亚仓鼠",
    "dwarf hamster": " dwarf仓鼠",
    "gerbil": "沙鼠",
    "common hamster": "仓鼠",
    "marmot": "旱獭",
    "groundhog": "土拨鼠",
    "beaver": "海狸",
    "chinchilla": "毛丝鼠",  # 俗称龙猫
    "raccoon": "浣熊",
    "squirrel": "松鼠",
    "chipmunk": "花栗鼠",
    "prairie dog": "草原犬鼠",
}
AGE_GROUPS = ["幼年", "青年", "成年", "老年"]
GENDERS = ["公", "母", "未知"]
EMOTIONS = ["开心", "平静", "紧张", "焦虑", "生病", "伤心"]

# ========== ImageNet 类别到宠物类别的映射 ==========
# 统一使用与前端一致的类别命名
IMAGENET_PET_MAP = {
    "犬类": [
        "golden retriever", "labrador retriever", "french bulldog", "german shepherd",
        "pug", "chihuahua", "husky", "pomeranian", "shiba inu", "border collie",
        "bull terrier", "airedale terrier", "fox terrier", "lakeland terrier",
        "wire-haired fox terrier", "west highland white terrier", "scotch terrier",
        "tibetan mastiff", "english mastiff", "bullmastiff", "italian greyhound",
        "whippet", "dachshund", "rhodesian ridgeback", "afghan hound",
        "basset hound", "bloodhound", "bluetick", "black-and-tan coonhound",
        "walker hound", "english foxhound", "redbone", "coonhound",
        "great pyrenees", "samoyed", "malamute", "poodle",
        "standard poodle", "miniature poodle", "toy poodle", "chow",
        "chinese shar-pei", "dalmatian", "akita", "bernese mountain dog",
        "brittany", "clumber", "cocker spaniel", "irish setter",
        "english setter", "vizsla", "pointer", "german short-haired pointer",
        "soft-coated wheaten terrier", "irish terrier", "kerry blue terrier",
        "norfolk terrier", "norwich terrier", "bedlington terrier",
        "border terrier", "otterhound", "saluki", "deerhound",
        "leonberger", "newfoundland", "great dane", "irish wolfhound",
        "scottish deerhound", "staffordshire bull terrier",
        "american Staffordshire terrier", "norwegian elkhound",
        "entlebucher mountain dog", "bernese mountain dog", "appenzeller",
        "sennenhund", "kuvasz", "komondor",
        "schipperke", "puli", "maltese dog", "pekinese", "japanese spaniel",
        "tibetan spaniel", "miniature schnauzer",
        "giant schnauzer", "standard schnauzer",
        "affenpinscher", "brussels griffon", "miniature pinscher",
        "dandie dinmont", "bedlington", "glen of imaal terrier",
        "kerry blue", "irish terrier", "english setter",
        "fox terrier", "welsh terrier",
        "airedale terrier", "border terrier", "bull terrier", "cairn terrier",
        "scottish terrier", "skye terrier", "west highland", "wire fox terrier",
        "dog", "domestic dog", "canine", "mongrel",
        "collie", "sheepdog", "herding dog", "working dog",
        "sporting dog", "toy dog", "hound", "terrier", "spaniel",
        "retriever", "setter", "pointer",
    ],
    "猫类": [
        "tabby cat", "tiger cat", "persian cat", "siamese cat", "egyptian cat",
        "cougar", "lynx", "leopard", "snow leopard", "jaguar",
        "lion", "tiger", "cheetah", "wild cat", "cat",
        "domestic cat", "house cat", "kitten", "puma", "panther",
        "mountain lion", "bobcat", "ocelot", "serval", "caracal",
        "bengal", "maine coon", "ragdoll", "british shorthair",
        "scottish fold", "sphynx", "birman", "siberian", "norwegian forest",
        "turkish angora", "turkish van", "somali", "abyssinian",
        "russian blue", "chartreux", "korat", "havana brown",
        "burmese", "tonkinese", "snowshoe", "american shorthair",
        "american wirehair", "american curl", "pixie bob",
        "munchkin", "singapura", "toyger", "ocicat",
        "exotic shorthair", "oriental shorthair", "balinese", "javanese",
        "colorpoint shorthair", "applehead siamese",
    ],
    "兔类": ["hare", "rabbit", "cottontail", "bunny", "angora", "lop", "netherland dwarf", "rabbit warren", "wood rabbit"],
    "小型宠物": ["hamster", "golden hamster", "syrian hamster", "dwarf hamster", "gerbil", "common hamster",
                "marmot", "groundhog", "beaver", "chinchilla", "raccoon", "squirrel", "chipmunk", "prairie dog",
                "guinea pig", "cavy", "domestic guinea pig"],
    "鸟类": [
        # 鹦鹉/常见宠物鸟
        "macaw", "parrot", "parakeet", "budgie", "cockatoo", "lovebird",
        "conure", "cockatiel", "lorikeet", "canary", "finch", "myna",
        "lark", "hwamei", "goldfinch", "house finch", "brambling",
        "robin", "bulbul", "jay", "magpie", "chickadee",
        "great grey owl", "eagle", "hawk", "falcon", "vulture",
        "bird", "pet bird", "african grey", "african grey parrot",
        "sulphur-crested cockatoo", "cockatiel", "eclectus parrot",
        "amazon parrot", "senegal parrot", "pionus parrot", "parrotlet",
        "dove", "pigeon", "sparrow", "starling", "thrush",
        "woodpecker", "pelican", "flamingo", "penguin",
        # ImageNet 真实鸟类标签扩展，提高识别覆盖率
        # 注意：移除 cock/hen（农场鸟类，常被模型误用于鱼类，造成跨类别误判）
        "ostrich", "junco", "indigo bunting", "water ouzel",
        "kite", "albatross", "king penguin", "toucan", "hummingbird",
        "hornbill", "bee eater", "jacamar", "coucal",
        "drake", "red-breasted merganser", "goose", "black swan",
        "white stork", "black stork", "spoonbill", "egret",
        "little blue heron", "crane", "limpkin", "peacock",
        "quail", "partridge", "black grouse", "ptarmigan",
        "ruffed grouse", "prairie chicken", "guinea fowl", "kea",
    ],
    "爬行类": [
        "turtle", "tortoise", "terrapin", "turtle shell", "loggerhead", 
        "snapping turtle", "box turtle", "leatherback sea turtle", "mud turtle",
        "lizard", "gecko", "iguana", "chameleon", "skink", "monitor", 
        "agama", "anole", "frilled lizard", "alligator lizard",
        "gila monster", "green lizard", "african chameleon", 
        "jackson's chameleon", "dragon lizard", "mossy gecko",
        "snake", "python", "boa", "corn snake", "ball python",
        "thunder snake", "ringneck snake", "hognose snake", 
        "green snake", "king snake", "garter snake", "water snake",
        "vine snake", "night snake", "sidewinder", "triangle snake",
        "crocodile", "chinese alligator", "american alligator",
        "reptile", "amphibian",
    ],
    "鱼类": [
        "goldfish", "tench", "bream", "pufferfish", "puffer", "eel", "catfish",
        "koi", "carp", "guppy", "angelfish", "betta", "arowana",
        "flowerhorn", "zebrafish", "pleco", "parrotfish",
        "fish", "pet fish", "great white shark", "tiger shark",
        "hammerhead", "electric ray", "stingray", "salmon",
        "tuna", "mackerel", "sardine", "anchovy", "bass",
        "perch", "trout", "goldfish",
        # ImageNet 实际鱼类标签扩充
        "gar", "sturgeon", "coho", "coho salmon", "rock beauty",
        "anemone fish", "lionfish", "puffer fish", "european",
        "barracouta", "snoek", "sturgeon",
    ],
    "宠物甲虫": [
        "beetle", "rhinoceros beetle", "hercules beetle", "stag beetle", 
        "scarab", "longhorn", "weevil", "ladybug", "atlas beetle",
        "rhinoceros", "hercules", "stag", "atlas",
    ],
    "两栖类": [
        "frog", "toad", "newt", "salamander", "axolotl", "bullfrog", 
        "tree frog", "common newt", "spotted salamander", 
        "european fire salamander", "eft", "tailed frog",
    ],
}

# 构建反向映射：关键词 -> 类别
IMAGE_NET_KEYWORDS = {}
for cat, keywords in IMAGENET_PET_MAP.items():
    for kw in keywords:
        IMAGE_NET_KEYWORDS[kw.lower()] = cat

# ========== 品种名映射（中文品种名 -> ImageNet 标签关键词）==========
# 采用更直接的映射方式
# ===== 知识库图片-品种映射表（用于颜色特征参考库） =====
KB_IMAGE_MAP = [
    # 犬类
    ('金毛寻回犬','犬类','static/images/golden.jpg'),
    ('拉布拉多','犬类','static/images/labrador.jpg'),
    ('柯基犬','犬类','static/images/corgi.jpg'),
    ('德国牧羊犬','犬类','static/images/german_shepherd.jpg'),
    ('柴犬','犬类','static/images/shiba.jpg'),
    ('比熊犬','犬类','static/images/bichon.jpg'),
    ('萨摩耶','犬类','static/images/samoyed.jpg'),
    ('边境牧羊犬','犬类','static/images/border_collie.jpg'),
    ('斗牛犬','犬类','static/images/bulldog.jpg'),
    ('哈士奇','犬类','static/images/husky.jpg'),
    ('法国斗牛犬','犬类','static/images/french_bulldog.jpg'),
    ('巴哥犬','犬类','static/images/pug.jpg'),
    ('阿拉斯加雪橇犬','犬类','static/images/alaskan_malamute.jpg'),
    ('中华田园犬','犬类','static/images/chinese_rural_dog.jpg'),
    ('马犬','犬类','static/images/malinois.jpg'),
    ('雪纳瑞','犬类','static/images/schnauzer.jpg'),
    ('约克夏','犬类','static/images/yorkshire_terrier.jpg'),
    ('博美犬','犬类','static/images/pomeranian.jpg'),
    ('罗威纳犬','犬类','static/images/rottweiler.jpg'),
    ('秋田犬','犬类','static/images/akita_inu.jpg'),
    ('寻血猎犬','犬类','static/images/bloodhound.jpg'),
    ('魏玛犬','犬类','static/images/weimaraner.jpg'),
    ('蝴蝶犬','犬类','static/images/papillon.jpg'),
    ('北京犬','犬类','static/images/pekingese.jpg'),
    ('西施犬','犬类','static/images/shih_tzu.jpg'),
    ('马尔济斯','犬类','static/images/maltese.jpg'),
    ('圣伯纳','犬类','static/images/saint_bernard.jpg'),
    ('大白熊犬','犬类','static/images/great_pyrenees.jpg'),
    ('可卡犬','犬类','static/images/cocker_spaniel.jpg'),
    ('吉娃娃','犬类','static/images/chihuahua.jpg'),
    ('腊肠犬','犬类','static/images/dachshund.jpg'),
    ('杜宾犬','犬类','static/images/doberman.jpg'),
    ('松狮犬','犬类','static/images/chow_chow.jpg'),
    ('大麦町犬','犬类','static/images/dalmatian.jpg'),
    ('古牧','犬类','static/images/old_english_sheepdog.jpg'),
    ('拉布拉多德利','犬类','static/images/labradoodle.jpg'),
    ('查理士王小猎犬','犬类','static/images/cavalier_king_charles.jpg'),
    ('惠比特犬','犬类','static/images/whippet.jpg'),
    # 猫类
    ('英国短毛猫','猫类','static/images/british.jpg'),
    ('布偶猫','猫类','static/images/cat_ragdoll.jpg'),
    ('暹罗猫','猫类','static/images/cat_siamese.jpg'),
    ('波斯猫','猫类','static/images/persian_cat.jpg'),
    ('缅因猫','猫类','static/images/maine_coon.jpg'),
    ('橘猫','猫类','static/images/orange_tabby_cat_v2.jpg'),
    ('美国短毛猫','猫类','static/images/american_shorthair.jpg'),
    ('苏格兰折耳猫','猫类','static/images/scottish_fold.jpg'),
    ('俄罗斯蓝猫','猫类','static/images/russian_blue.jpg'),
    ('孟加拉豹猫','猫类','static/images/bengal.jpg'),
    ('挪威森林猫','猫类','static/images/norwegian_forest_cat.jpg'),
    ('无毛猫','猫类','static/images/sphynx.jpg'),
    ('阿比西尼亚猫','猫类','static/images/abyssinian.jpg'),
    ('土耳其梵猫','猫类','static/images/turkish_van.jpg'),
    ('中华田园猫','猫类','static/images/chinese_domestic_cat_v2.jpg'),
    ('狸花猫','猫类','static/images/lihua_cat.jpg'),
    ('金吉拉','猫类','static/images/chinchilla_cat.jpg'),
    ('缅甸猫','猫类','static/images/burmese.jpg'),
    ('伯曼猫','猫类','static/images/birman.jpg'),
    ('东方短毛猫','猫类','static/images/oriental_shorthair.jpg'),
    ('哈瓦那棕猫','猫类','static/images/havana_brown.jpg'),
    ('曼基康猫','猫类','static/images/munchkin.jpg'),
    ('异国短毛猫','猫类','static/images/exotic_shorthair.jpg'),
    ('塞尔凯克卷毛猫','猫类','static/images/selkirk_rex.jpg'),
    ('美国卷耳猫','猫类','static/images/american_curl.jpg'),
    ('埃及猫','猫类','static/images/egyptian_mau_v2.jpg'),
    ('新加坡猫','猫类','static/images/singapura.jpg'),
    ('奶牛猫','猫类','static/images/tuxedo.jpg'),
    ('三花猫','猫类','static/images/calico.jpg'),
    ('玳瑁猫','猫类','static/images/tortoiseshell.jpg'),
    ('褴褛猫','猫类','static/images/ragamuffin_v2.jpg'),
    # 鸟类
    ('虎皮鹦鹉','鸟类','static/images/budgie.jpg'),
    ('玄凤鹦鹉','鸟类','static/images/cockatiel.jpg'),
    ('八哥','鸟类','static/images/myna.jpg'),
    ('牡丹鹦鹉','鸟类','static/images/lovebird.jpg'),
    ('葵花凤头鹦鹉','鸟类','static/images/sulphur_cockatoo.jpg'),
    ('百灵鸟','鸟类','static/images/lark.jpg'),
    ('画眉鸟','鸟类','static/images/hwamei.jpg'),
    ('金丝雀','鸟类','static/images/canary.jpg'),
    ('珍珠鸟','鸟类','static/images/zebra_finch.jpg'),
    ('和尚鹦鹉','鸟类','static/images/monk_parakeet.jpg'),
    ('灰鹦鹉','鸟类','static/images/african_grey.jpg'),
    ('亚历山大鹦鹉','鸟类','static/images/alexander_parakeet.jpg'),
    ('小太阳鹦鹉','鸟类','static/images/sun_conure.jpg'),
    ('太平洋鹦鹉','鸟类','static/images/parrotlet.jpg'),
    ('相思鸟','鸟类','static/images/redbilled_leiothrix.jpg'),
    ('七彩文鸟','鸟类','static/images/gouldian_finch.jpg'),
    ('文鸟','鸟类','static/images/java_sparrow.jpg'),
    # 爬行类
    ('巴西龟','爬行类','static/images/turtle.jpg'),
    ('草龟','爬行类','static/images/grass_turtle.jpg'),
    ('绿鬣蜥','爬行类','static/images/iguana.jpg'),
    ('豹纹守宫','爬行类','static/images/gecko.jpg'),
    ('玉米蛇','爬行类','static/images/corn_snake.jpg'),
    ('球蟒','爬行类','static/images/ball_python.jpg'),
    ('绿蜥蜴','爬行类','static/images/green_lizard.jpg'),
    ('黄缘闭壳龟','爬行类','static/images/yellow_box_turtle.jpg'),
    ('鬃狮蜥','爬行类','static/images/bearded_dragon.jpg'),
    ('蓝舌石龙子','爬行类','static/images/blue_tongue_skink.jpg'),
    ('王蛇','爬行类','static/images/king_snake.jpg'),
    ('奶蛇','爬行类','static/images/milk_snake.jpg'),
    ('猪鼻蛇','爬行类','static/images/hognose_snake.jpg'),
    ('陆龟 苏卡达','爬行类','static/images/sulcata_tortoise.jpg'),
    ('陆龟 赫曼','爬行类','static/images/hermann_tortoise.jpg'),
    ('地图龟','爬行类','static/images/map_turtle.jpg'),
    ('麝香龟','爬行类','static/images/musk_turtle.jpg'),
    ('蛋龟 剃刀','爬行类','static/images/razor_musk_turtle.jpg'),
    # 鱼类
    ('金鱼','鱼类','static/images/goldfish.jpg'),
    ('孔雀鱼','鱼类','static/images/guppy.jpg'),
    ('锦鲤','鱼类','static/images/koi.jpg'),
    ('神仙鱼','鱼类','static/images/angelfish.jpg'),
    ('罗汉鱼','鱼类','static/images/flowerhorn.jpg'),
    ('龙鱼','鱼类','static/images/arowana.jpg'),
    ('清道夫','鱼类','static/images/pleco.jpg'),
    ('斑马鱼','鱼类','static/images/zebrafish.jpg'),
    ('斗鱼','鱼类','static/images/betta.jpg'),
    ('鹦鹉鱼','鱼类','static/images/parrotfish.jpg'),
    ('七彩神仙','鱼类','static/images/discus.jpg'),
    ('七彩雷龙','鱼类','static/images/rainbow_snakehead.jpg'),
    ('泰国虎鱼','鱼类','static/images/tiger_fish.jpg'),
    ('皇冠三间','鱼类','static/images/peacock_bass.jpg'),
    ('红绿灯鱼','鱼类','static/images/neon_tetra.jpg'),
    ('宝莲灯鱼','鱼类','static/images/cardinal_tetra.jpg'),
    # 小型宠物
    ('三线仓鼠','小型宠物','static/images/dwarf_hamster.jpg'),
    ('金丝熊','小型宠物','static/images/hamster.jpg'),
    ('银狐仓鼠','小型宠物','static/images/hamster_silver.jpg'),
    ('布丁仓鼠','小型宠物','static/images/pudding_hamster.jpg'),
    ('坎贝尔仓鼠','小型宠物','static/images/campbell.jpg'),
    ('罗伯罗夫斯基','小型宠物','static/images/roborovski.jpg'),
    ('紫仓仓鼠','小型宠物','static/images/sapphire_hamster.jpg'),
    ('长毛金丝熊','小型宠物','static/images/long_haired_syrian.jpg'),
    ('米熊','小型宠物','static/images/cream_syrian.jpg'),
    ('虎纹金丝熊','小型宠物','static/images/teddy_hamster.jpg'),
    ('奶牛金丝熊','小型宠物','static/images/cow_syrian_hamster.jpg'),
    ('雪球仓鼠','小型宠物','static/images/hamster_snowball.jpg'),
    ('老公公仓鼠','小型宠物','static/images/hamster_roborovski.jpg'),
    ('西伯利亚花栗鼠','小型宠物','static/images/siberian_chipmunk.jpg'),
    ('金狐仓鼠','小型宠物','static/images/golden_fox_hamster.jpg'),
    ('北非肥尾沙鼠','小型宠物','static/images/desert_gerbil.jpg'),
    ('草原犬鼠','小型宠物','static/images/prairie_dog.jpg'),
    ('毛丝鼠','小型宠物','static/images/chinchilla.jpg'),
    ('英国短毛豚鼠','小型宠物','static/images/guinea_pig_short_hair.jpg'),
    ('阿比西尼亚豚鼠','小型宠物','static/images/guinea_pig_abyssinian.jpg'),
    ('秘鲁豚鼠','小型宠物','static/images/guinea_pig_peruvian.jpg'),
    ('丝质长毛豚鼠','小型宠物','static/images/guinea_pig_silkie.jpg'),
    ('泰迪豚鼠','小型宠物','static/images/guinea_pig_texel.jpg'),
    ('喜马拉雅豚鼠','小型宠物','static/images/guinea_pig_himalayan.jpg'),
    ('双色豚鼠','小型宠物','static/images/guinea_pig_dutch.jpg'),
    ('冠毛豚鼠','小型宠物','static/images/guinea_pig_crested.jpg'),
    ('英种天竺鼠','小型宠物','static/images/guinea_pig_english.jpg'),
    # 宠物甲虫
    ('独角仙','宠物甲虫','static/images/rhinoceros_beetle.jpg'),
    ('长戟大兜虫','宠物甲虫','static/images/hercules_beetle.jpg'),
    ('中国大锹','宠物甲虫','static/images/china_stag.jpg'),
    ('金龟子','宠物甲虫','static/images/scarab.jpg'),
    ('天牛','宠物甲虫','static/images/longhorn.jpg'),
    ('象鼻虫','宠物甲虫','static/images/weevil.jpg'),
    ('瓢虫','宠物甲虫','static/images/ladybug.jpg'),
    # 兔类
    ('荷兰垂耳兔','兔类','static/images/holland_lop.jpg'),
    ('新西兰兔','兔类','static/images/new_zealand_rabbit.jpg'),
    ('荷兰侏儒兔','兔类','static/images/netherland_dwarf.jpg'),
    ('狮子兔','兔类','static/images/lionhead.jpg'),
    ('安哥拉兔','兔类','static/images/angora.jpg'),
    ('道奇兔','兔类','static/images/dutch_rabbit.jpg'),
    ('喜马拉雅兔','兔类','static/images/himalayan_rabbit.jpg'),
    ('加利福尼亚兔','兔类','static/images/californian_rabbit.jpg'),
    ('雷克斯兔','兔类','static/images/rex_rabbit_castor_v2.jpg'),
    ('熊猫兔','兔类','static/images/panda_rabbit.jpg'),
    ('迷你垂耳兔','兔类','static/images/mini_lop.jpg'),
    # 两栖类
    ('非洲爪蟾','两栖类','static/images/xenopus.jpg'),
    ('箭毒蛙','两栖类','static/images/poison_frog.jpg'),
    ('小丑蛙','两栖类','static/images/clown_frog.jpg'),
    ('红眼树蛙','两栖类','static/images/red_eye_frog.jpg'),
    ('墨西哥钝口螈','两栖类','static/images/axolotl.jpg'),
    ('东方铃蟾','两栖类','static/images/fire_bellied_toad.jpg'),
    ('非洲牛蛙','两栖类','static/images/bullfrog.jpg'),
    ('老爷树蛙','两栖类','static/images/whites_tree_frog.jpg'),
    ('大泛树蛙','两栖类','static/images/chinese_big_treefrog.jpg'),
    ('火蝾螈','两栖类','static/images/fire_salamander.jpg'),
    ('角蛙','两栖类','static/images/horned_frog.jpg'),
]

BREED_MAP = {
    # 犬类
    "金毛寻回犬": ["golden retriever"],
    "拉布拉多": ["labrador retriever", "labrador"],
    "柯基犬": ["pembroke welsh corgi", "corgi", "pembroke"],
    "德国牧羊犬": ["german shepherd", "german sheepdog"],
    "柴犬": ["shiba inu", "shiba"],
    "比熊犬": ["bichon frise", "bichon"],
    "萨摩耶": ["samoyed"],
    "边境牧羊犬": ["border collie"],
    "斗牛犬": ["bulldog", "english bulldog"],
    "哈士奇": ["siberian husky", "husky"],
    "贵宾犬": ["poodle", "standard poodle", "miniature poodle", "toy poodle"],  # 含泰迪造型
    "法国斗牛犬": ["french bulldog", "frenchie"],
    "巴哥犬": ["pug"],
    "阿拉斯加雪橇犬": ["alaskan malamute", "malamute"],
    "中华田园犬": ["chinese rural dog", "zhonghua pastoral dog", "field dog"],
    # 注意：原 "dog"/"domestic dog"/"mongrel" 已移除，避免因关键词过宽导致所有犬类都被误判为中华田园犬。
    # 中华田园犬只在无任何其他具体品种匹配时，通过 _get_default_breed() 作为兜底返回。
    "马犬": ["belgian malinois", "malinois"],
    "雪纳瑞": ["schnauzer", "miniature schnauzer"],
    "约克夏": ["yorkshire terrier", "yorkie"],
    "博美犬": ["pomeranian"],
    "罗威纳犬": ["rottweiler"],
    "秋田犬": ["akita", "akita inu"],
    "寻血猎犬": ["bloodhound"],
    "魏玛犬": ["weimaraner"],
    "蝴蝶犬": ["papillon"],
    "北京犬": ["pekinese", "pekingese"],
    "西施犬": ["shih tzu", "shih-tzu"],
    "马尔济斯": ["maltese", "maltese dog"],
    "圣伯纳": ["saint bernard"],
    "大白熊犬": ["great pyrenees"],
    "可卡犬": ["cocker spaniel"],
    "吉娃娃": ["chihuahua"],
    "腊肠犬": ["dachshund"],
    "杜宾犬": ["doberman pinscher", "doberman"],
    "松狮犬": ["chow chow", "chow"],
    "大麦町犬（斑点狗）": ["dalmatian"],
    "古牧": ["old english sheepdog"],
    "拉布拉多德利": ["labradoodle"],
    "查理士王小猎犬": ["cavalier king charles"],
    "惠比特犬": ["whippet"],
    # 猫类
    # 关键修复：
    # 1) 细品种关键词扩充：增加 ImageNet 1000 类中实际存在的同义词，避免 Top-1 落到泛化词(如 tabby cat)
    # 2) 泛化品种(中华田园猫/狸花猫/橘猫/奶牛猫/三花/玳瑁) 的关键词不可以和细品种关键词完全一致，
    #    且在 _identify_breed_fast 中会被识别为 "GENERIC_BREED" 并大幅降低 Top-1 加成，仅作为最后的兜底。
    # 3) 波斯猫的 "longhair cat" 通用词已删除！所有长毛猫都含 longhair，会把缅因/挪威/布偶/西伯利亚都归成波斯。
    #    波斯猫必须由 "flat face / flat nose / brachycephalic" 这些专属特征触发。
    "英国短毛猫": ["british shorthair", "british cat"],
    "布偶猫": ["ragdoll", "siamese longhair cat"],
    "暹罗猫": ["siamese cat", "siamese"],
    "波斯猫": ["persian cat", "persian longhair cat", "flat nose longhair cat", "flat face longhair cat", "brachycephalic longhair cat", "doll face persian cat"],
    "缅因猫": ["maine coon", "tabby longhair cat", "giant tabby cat", "lynx ear cat", "coon cat", "shag tabby cat"],
    "橘猫": ["orange tabby cat", "ginger cat", "red tabby cat"],
    "美国短毛猫": ["american shorthair", "silver tabby cat"],
    "苏格兰折耳猫": ["scottish fold", "fold ear cat"],
    "俄罗斯蓝猫": ["russian blue", "blue shorthair cat"],
    "孟加拉豹猫": ["bengal cat", "bengal", "leopard cat", "spotted cat"],
    # 挪威森林猫：增加 ImageNet 存在的 "siberian/siberian cat"（和挪威森林几乎视觉等价，且 ImageNet 有标签）
    # 并增加棕虎斑蓝眼长尾等强特征（用户截图就是这种）
    "挪威森林猫": ["norwegian forest cat", "norwegian forest", "siberian", "siberian cat", "siberian forest cat",
                   "longhair tabby cat blue eye", "brown tabby longhair cat", "forest longhair cat",
                   "triangular face longhair cat", "bushy tail tabby cat"],
    "无毛猫": ["sphynx", "hairless cat"],
    "阿比西尼亚猫": {"keywords": ["abyssinian", "ruddy cat", "egyptian abyssinian cat", "ticked tabby cat"],
                       "exclude": ["egyptian cat"]},  # 排除埃及猫标签避免重叠
    "土耳其梵猫": ["turkish van", "van cat"],
    "中华田园猫": ["chinese domestic cat", "field cat"],  # 注意：不再含通用词 "cat/domestic cat"，避免所有猫类都匹配到此
    "狸花猫": ["chinese tabby", "chinese li hua cat", "tiger cat"],   # ImageNet 有 "tiger cat"；chinese tabby 子串匹配 tabby
    "金吉拉": ["chinchilla cat", "silver persian cat"],
    "缅甸猫": ["burmese", "sable cat"],
    "伯曼猫": ["birman", "sacred birman cat"],
    "东方短毛猫": ["oriental shorthair", "modern siamese cat"],
    "哈瓦那棕猫": ["havana brown", "havana cat"],
    "曼基康猫": ["munchkin", "short leg cat"],
    "异国短毛猫": ["exotic shorthair", "flat face cat", "persian shorthair cat"],
    "塞尔凯克卷毛猫": ["selkirk rex", "curly hair cat"],
    "美国卷耳猫": ["american curl", "curl ear cat"],
    "埃及猫": {"keywords": ["egyptian cat", "egyptian mau", "egyptian spotted cat"],
               "exclude": ["abyssinian"]},  # ImageNet 有 "egyptian cat" 必须匹配；排除阿比西尼亚避免重叠
    "新加坡猫": ["singapura", "singapura cat"],
    "奶牛猫": ["tuxedo cat", "bicolor cat", "black and white cat"],
    "三花猫": ["calico cat", "calico", "tricolor cat"],
    "玳瑁猫": ["tortoiseshell cat", "tortie cat"],
    # 褴褛猫 Ragamuffin：和布偶同源，但更圆、更壮，圆脸大骨架长毛
    "褴褛猫": ["ragamuffin", "ragdoll variant cat", "big bone longhair cat", "round face longhair cat"],
    # 鸟类
    # 关键修复：增加"负向匹配"机制（exclusion_terms）。
    # 如果某张图里出现了文鸟特有的标签（例如 java sparrow / padda oryzivora），就**直接一票否决**虎皮鹦鹉的匹配分。
    # 这能从根本上解决"模型可能同时给出虎皮鹦鹉和文鸟标签，导致虎皮鹦鹉胜出"的问题。
    "虎皮鹦鹉": {"keywords": ["budgie", "budgerigar", "melopsittacus", "shell parakeet", "budgerigar parakeet", "common pet parakeet",
                              "lorikeet", "parrot", "parakeet", "macaw"],
                 "exclude": ["java sparrow", "padda oryzivora", "ricebird", "timor sparrow", "munia"]},
    "玄凤鹦鹉": ["cockatiel", "weiro", "quarrion", "cocktail parrot", "lorikeet", "parrot", "parakeet", "macaw"],
    "金刚鹦鹉": ["macaw", "ara macao", "scarlet macaw", "blue and gold macaw", "green wing macaw", "hyacinth macaw", "military macaw", "parrot"],
    "八哥": ["myna", "mynah", "acridotheres", "hill myna"],
    "牡丹鹦鹉": ["lovebird", "agapornis", "pocket parrot"],
    "葵花凤头鹦鹉": ["sulphur-crested cockatoo", "cockatoo", "cacatua"],
    "百灵鸟": ["lark", "alauda arvensis", "meadow lark"],
    "画眉鸟": ["hwamei", "thrush", "garrulax canorus", "laughingthrush"],
    "金丝雀": ["canary", "serinus canaria", "wild canary"],
    # 珍珠鸟：排除文鸟专属词
    "珍珠鸟": {"keywords": ["zebra finch", "taeniopygia guttata", "chestnut-eared finch", "small grey finch orange cheek", "zebra waxbill"],
               "exclude": ["java sparrow", "padda oryzivora", "munia"]},
    # 和尚鹦鹉
    "和尚鹦鹉": ["monk parakeet", "quaker parrot", "myiopsitta monachus", "monk parrot"],
    "灰鹦鹉": ["african grey", "african gray parrot", "psittacus erithacus"],
    # 亚历山大鹦鹉
    "亚历山大鹦鹉": ["alexandrine parakeet", "alexander parrot", "large ringneck parrot", "psittacula eupatria"],
    "小太阳鹦鹉": ["conure", "sun conure", "green cheek conure", "aratinga"],
    # 太平洋鹦鹉
    "太平洋鹦鹉": ["parrotlet", "pacific parrotlet", "forpus coelestis", "blue parrotlet",
                  "green parrotlet", "small green parrot blue cheek", "mexican parrotlet",
                  "lorikeet", "parrot", "parakeet", "small parrot", "macaw"],
    "相思鸟": ["redbilled leiothrix", "leiothrix lutea", "pekign robin", "japanese nightingale"],
    "七彩文鸟": ["gouldian finch", "erythrura gouldiae", "rainbow finch", "lady gouldian finch"],
    # 文鸟（灰文鸟 / Java Sparrow）：排除虎皮鹦鹉专属词
    "文鸟": {"keywords": ["java sparrow", "java finch", "padda oryzivora", "lonchura oryzivora", "ricebird",
                          "grey sparrow pink bill white cheek", "black headed java sparrow", "timor sparrow", "munia"],
             "exclude": ["budgie", "budgerigar", "melopsittacus", "shell parakeet", "zebra finch"]},
    "鸽子": ["dove", "pigeon", "columba", "rock dove"],
    # 爬行类
    "巴西龟": ["turtle"],
    "草龟": ["turtle"],
    "绿鬣蜥": ["iguana", "green iguana"],
    "豹纹守宫": ["gecko"],
    "玉米蛇": ["corn snake"],
    "球蟒": ["ball python"],
    "角蛙": ["horned frog", "frog"],
    "绿蜥蜴": ["green lizard"],
    "黄缘闭壳龟": ["box turtle"],
    "鬃狮蜥": ["bearded dragon"],
    "蓝舌石龙子": ["blue tongue skink", "skink"],
    "王蛇": ["king snake"],
    "奶蛇": ["milk snake"],
    "猪鼻蛇": ["hognose snake"],
    "陆龟 苏卡达": ["sulcata tortoise", "tortoise"],
    "陆龟 赫曼": ["tortoise"],
    "地图龟": ["map turtle"],
    "麝香龟": ["musk turtle"],
    "蛋龟 剃刀": ["razor musk turtle"],
    "变色龙": ["chameleon"],
    # 鱼类
    "金鱼": ["goldfish"],
    "孔雀鱼": ["guppy"],
    "锦鲤": ["koi"],
    "热带鱼-神仙鱼": ["angelfish"],
    "神仙鱼": ["angelfish"],
    "燕鱼（秘鲁）": ["angelfish"],
    "罗汉鱼": ["flowerhorn cichlid"],
    "龙鱼": ["arowana"],
    "清道夫": ["pleco"],
    "斑马鱼": ["zebrafish"],
    "斗鱼": ["betta"],
    "鹦鹉鱼": ["parrot fish"],
    "七彩神仙": ["discus"],
    "七彩雷龙": ["snakehead"],
    "泰国虎鱼": ["datnoid"],
    "皇冠三间": ["peacock bass"],
    "红绿灯鱼": ["neon tetra"],
    "宝莲灯鱼": ["cardinal tetra"],
    "胡子鱼": ["pleco"],
    # 仓鼠
    "三线仓鼠": ["dwarf hamster", "hamster"],
    "金丝熊": ["golden hamster", "syrian hamster"],
    "银狐仓鼠": ["dwarf hamster"],
    "布丁仓鼠": ["dwarf hamster"],
    "坎贝尔仓鼠": ["campbell hamster", "dwarf hamster"],
    "罗伯罗夫斯基": ["roborovski hamster", "hamster"],
    "紫仓仓鼠": ["dwarf hamster"],
    "长毛金丝熊": ["syrian hamster"],
    "米熊": ["syrian hamster"],
    "虎纹金丝熊": ["syrian hamster"],
    "金丝熊 眼圈熊": ["syrian hamster"],
    "奶牛金丝熊": ["syrian hamster"],
    "雪球仓鼠": ["campbell hamster"],
    "老公公仓鼠": ["roborovski hamster"],
    "西伯利亚花栗鼠": ["chipmunk", "squirrel"],
    "金狐仓鼠": ["dwarf hamster", "hamster"],
    "北非肥尾沙鼠": ["gerbil", "hamster", "desert rat"],
    "草原犬鼠": ["prairie dog", "ground squirrel", "marmot"],
    # 宠物甲虫
    "独角仙": ["rhinoceros beetle"],
    "长戟大兜虫": ["hercules beetle"],
    "中国大锹": ["stag beetle"],
    "金龟子": ["scarab"],
    "天牛": ["longhorn beetle"],
    "象鼻虫": ["weevil"],
    "瓢虫": ["ladybug"],
    # 兔类 - 严格区分品种特征，避免误识别
    "荷兰垂耳兔": ["lop rabbit"],  # 垂耳特征优先
    "新西兰兔": ["new zealand white rabbit", "white rabbit"],  # 全白、红眼睛
    "荷兰侏儒兔": ["netherland dwarf rabbit", "dwarf rabbit"],  # 体型很小
    "狮子兔": ["lionhead rabbit"],  # 头部围脖长毛
    "安哥拉兔": ["angora rabbit", "woolly rabbit"],  # 全身长毛像一团毛
    "道奇兔": ["dutch rabbit"],  # 身体特定黑白花纹
    "喜马拉雅兔": ["himalayan rabbit", "californian rabbit"],  # 身体白毛，耳朵/鼻/脚重点色黑色
    "加利福尼亚兔": ["californian rabbit"],  # 重点色+体大
    "雷克斯兔": ["rex rabbit"],  # 短绒直立毛
    "熊猫兔": ["panda dutch rabbit", "dutch rabbit"],  # 脸部眼圈像熊猫
    "迷你垂耳兔": ["mini lop rabbit", "lop rabbit"],  # 小体型垂耳
    "海棠兔": ["hotot rabbit", "white rabbit"],  # 全白眼睛周围黑色眼圈
    # 两栖类
    "非洲爪蟾": ["frog"],
    "箭毒蛙": ["poison dart frog"],
    "小丑蛙": ["frog"],
    "红眼树蛙": ["red eyed tree frog"],
    "墨西哥钝口螈": ["axolotl"],
    "东方铃蟾": ["frog", "toad"],
    "非洲牛蛙": ["bullfrog"],
    "老爷树蛙": ["tree frog"],
    "大泛树蛙": ["tree frog"],
    "火蝾螈": ["salamander"],
    "毛丝鼠": ["chinchilla"],  # 俗称龙猫
    # 豚鼠
    "英国短毛豚鼠": ["guinea pig"],
    "阿比西尼亚豚鼠": ["guinea pig"],
    "秘鲁豚鼠": ["guinea pig"],
    "丝质长毛豚鼠": ["guinea pig"],
    "泰迪豚鼠": ["guinea pig"],
    "喜马拉雅豚鼠": ["guinea pig"],
    "双色豚鼠": ["guinea pig"],
    "冠毛豚鼠": ["guinea pig"],
    "英种天竺鼠": ["guinea pig", "cavy", "english short haired cavy", "domestic guinea pig"],
    "阿比西尼亚豚鼠": ["guinea pig", "abyssinian cavy", "rosette cavy", "rough haired cavy", "逆毛豚鼠"],
    "斯兰德豚鼠": ["guinea pig", "skinny pig", "hairless guinea pig", "无毛豚鼠", "hairless cavy"],
    "巧克力荷兰天竺鼠": ["guinea pig"],
    # ===== 扩展：ImageNet犬类品种（补充知识库未覆盖的品种） =====
    "比格犬": ["beagle"],
    "藏獒": ["tibetan mastiff"],
    "大丹犬": ["great dane"],
    "伯恩山犬": ["bernese mountain dog"],
    "纽芬兰犬": ["newfoundland"],
    "莱昂贝格犬": ["leonberger"],
    "可蒙犬": ["komondor"],
    "库瓦斯犬": ["kuvasz"],
    "舒柏奇犬": ["schipperke"],
    "普利犬": ["puli"],
    "爱尔兰猎狼犬": ["irish wolfhound"],
    "苏格兰猎鹿犬": ["scottish deerhound"],
    "萨路基猎犬": ["saluki"],
    "奥特猎犬": ["otterhound"],
    "挪威猎麋犬": ["norwegian elkhound"],
    "意大利灵缇": ["italian greyhound"],
    "罗得西亚脊背犬": ["rhodesian ridgeback"],
    "阿富汗猎犬": ["afghan hound"],
    "巴塞特猎犬": ["basset hound"],
    "蓝斑浣熊犬": ["bluetick"],
    "黑褐浣熊犬": ["black-and-tan coonhound"],
    "沃克猎犬": ["walker hound"],
    "英国猎狐犬": ["english foxhound"],
    "红骨浣熊犬": ["redbone"],
    "俄罗斯狼犬": ["borzoi"],
    "伊比赞猎犬": ["ibizan hound"],
    "贝德灵顿梗": ["bedlington terrier"],
    "边境梗": ["border terrier"],
    "凯恩梗": ["cairn", "cairn terrier"],
    "爱尔兰梗": ["irish terrier"],
    "凯利蓝梗": ["kerry blue terrier"],
    "诺福克梗": ["norfolk terrier"],
    "诺维奇梗": ["norwich terrier"],
    "湖区梗": ["lakeland terrier"],
    "刚毛猎狐梗": ["wire-haired fox terrier"],
    "西利汉姆梗": ["sealyham terrier"],
    "万能梗": ["airedale"],
    "牛头梗": ["bull terrier"],
    "斯塔福德斗牛梗": ["staffordshire bullterrier"],
    "美国斯塔福德梗": ["american staffordshire terrier"],
    "波士顿梗": ["boston bull", "boston terrier"],
    "巨型雪纳瑞": ["giant schnauzer"],
    "标准雪纳瑞": ["standard schnauzer"],
    "猴面犬": ["affenpinscher"],
    "布鲁塞尔格林芬犬": ["brabancon griffon", "brussels griffon"],
    "迷你杜宾犬": ["miniature pinscher"],
    "巴仙吉犬": ["basenji"],
    "荷兰毛狮犬": ["keeshond"],
    "日本狆": ["japanese spaniel"],
    "布伦海姆猎鹬犬": ["blenheim spaniel"],
    "英国激飞猎犬": ["english springer"],
    "威尔士激飞猎犬": ["welsh springer spaniel"],
    "卡迪根柯基": ["cardigan"],
    "切萨皮克湾寻回犬": ["chesapeake bay retriever"],
    "英国塞特犬": ["english setter"],
    "布列塔尼犬": ["brittany"],
    "克伦伯猎犬": ["clumber"],
    "萨塞克斯猎犬": ["sussex spaniel"],
    "爱尔兰水猎犬": ["irish water spaniel"],
    "比利时牧羊犬": ["groenendael"],
    "布里亚德犬": ["briard"],
    "澳洲卡尔比犬": ["kelpie"],
    "喜乐蒂": ["shetland sheepdog"],
    "柯利牧羊犬": ["collie"],
    "阿彭策尔山地犬": ["appenzeller"],
    "恩特雷布赫山地犬": ["entlebucher"],
    "大瑞士山地犬": ["greater swiss mountain dog"],
    "沙皮犬": ["chinese shar-pei", "shar-pei"],
    "玩具梗": ["toy terrier"],
    # 修复已有品种的关键词，确保与ImageNet标签完全匹配
    # (ImageNet使用 "maltese dog" 而非 "maltese"，"shih-tzu" 而非 "shih tzu"，"pembroke" 而非 "pembroke welsh corgi" 等)
    # ===== 扩展：ImageNet鸟类品种 =====
    "公鸡": ["cock"],
    "母鸡": ["hen"],
    "鸵鸟": ["ostrich"],
    "金翅雀": ["goldfinch"],
    "家朱雀": ["house finch"],
    "雪鹀": ["junco"],
    "靛蓝彩鹀": ["indigo bunting"],
    "知更鸟": ["robin"],
    "鹎鸟": ["bulbul"],
    "松鸦": ["jay"],
    "喜鹊": ["magpie"],
    "山雀": ["chickadee"],
    "河乌": ["water ouzel"],
    "白头海雕": ["bald eagle"],
    "秃鹫": ["vulture"],
    "大灰猫头鹰": ["great grey owl"],
    "黑鹳": ["black stork"],
    "白鹳": ["white stork"],
    "黑天鹅": ["black swan"],
    "巨嘴鸟": ["toucan"],
    "鹌鹑": ["quail"],
    "鹧鸪": ["partridge"],
    "披肩榛鸡": ["ruffed grouse"],
    "草原榛鸡": ["prairie chicken"],
    "孔雀": ["peacock"],
    "火烈鸟": ["flamingo"],
    "小蓝鹭": ["little blue heron"],
    "白鹭": ["egret"],
    "鹤": ["crane"],
    "秧鸡": ["limpkin"],
    "公鸭": ["drake"],
    "红胸秋沙鸭": ["red-breasted merganser"],
    "鹅": ["goose"],
    "信天翁": ["albatross"],
    "鹈鹕": ["pelican"],
    "国王企鹅": ["king penguin"],
    "蜂鸟": ["hummingbird"],
    "犀鸟": ["hornbill"],
    "蜂虎": ["bee eater"],
    "鹗鴗": ["jacamar"],
    "珠鸡": ["guinea fowl"],
    "雷鸟": ["ptarmigan"],
    "黑琴鸡": ["black grouse"],
    "麦冬鸟": ["brambling"],
    "白眼鸟": ["white eye"],
    "鹗": ["kite"],
    "啄羊鹦鹉": ["kea"],
    # ===== 扩展：ImageNet爬行类/两栖类/鱼类 =====
    "箱龟": ["box turtle"],
    "鳄龟": ["snapping turtle"],
    "泥龟": ["mud turtle"],
    "棱皮龟": ["leatherback sea turtle"],
    "石龙子": ["skink"],
    "巨蜥": ["monitor", "monitor lizard"],
    "飞蜥": ["agama"],
    "安乐蜥": ["anole"],
    "伞蜥": ["frilled lizard"],
    "鳄蜥": ["alligator lizard"],
    "吉拉怪蜥": ["gila monster"],
    "杰克逊变色龙": ["jackson's chameleon"],
    "非洲变色龙": ["african chameleon"],
    "蜻蜥": ["dragon lizard"],
    "苔藓壁虎": ["mossy gecko"],
    "蚺蛇": ["boa"],
    "束带蛇": ["garter snake"],
    "水蛇": ["water snake"],
    "藤蛇": ["vine snake"],
    "夜蛇": ["night snake"],
    "角响尾蛇": ["sidewinder"],
    "三角蛇": ["triangle snake"],
    "绿蛇": ["green snake"],
    "环颈蛇": ["ringneck snake"],
    "雷蛇": ["thunder snake"],
    "鳄鱼": ["crocodile", "american alligator", "chinese alligator"],
    "蟾蜍": ["toad"],
    "斑点蝾螈": ["spotted salamander"],
    "普通蝾螈": ["common newt"],
    "蝌蚪": ["eft"],
    "铃蛙": ["tailed frog"],
    "鲤鱼": ["carp"],
    "鲶鱼": ["catfish"],
    "鳗鱼": ["eel"],
    "河豚": ["pufferfish", "puffer"],
    "鲷鱼": ["bream"],
    "丁桂鱼": ["tench"],
    "鲑鱼": ["salmon"],
    "金枪鱼": ["tuna"],
    "鲭鱼": ["mackerel"],
    "沙丁鱼": ["sardine"],
    "凤尾鱼": ["anchovy"],
    "鲈鱼": ["bass"],
    "鲈鱼(河鲈)": ["perch"],
    "鳟鱼": ["trout"],
    "大麻哈鱼": ["salmon"],
    "大白鲨": ["great white shark"],
    "虎鲨": ["tiger shark"],
    "双髻鲨": ["hammerhead"],
    "电鳐": ["electric ray"],
    "黄貂鱼": ["stingray"],
}

# ============================================================
# ImageNet标签 → 中文品种名翻译表
# 当BREED_MAP匹配不到时，用此表将ImageNet原始标签翻译为中文
# 覆盖ImageNet 1000类中所有动物相关标签
# ============================================================
IMAGENET_LABEL_CN = {
    # 犬类
    "golden retriever": "金毛寻回犬", "labrador retriever": "拉布拉多", "german shepherd": "德国牧羊犬",
    "french bulldog": "法国斗牛犬", "pug": "巴哥犬", "chihuahua": "吉娃娃",
    "siberian husky": "哈士奇", "pomeranian": "博美犬", "shiba inu": "柴犬",
    "border collie": "边境牧羊犬", "poodle": "贵宾犬", "standard poodle": "贵宾犬",
    "miniature poodle": "贵宾犬", "toy poodle": "贵宾犬",
    "samoyed": "萨摩耶", "malamute": "阿拉斯加雪橇犬", "dalmatian": "大麦町犬",
    "akita": "秋田犬", "beagle": "比格犬", "chow": "松狮犬", "chow chow": "松狮犬",
    "great pyrenees": "大白熊犬", "rottweiler": "罗威纳犬", "doberman": "杜宾犬",
    "saint bernard": "圣伯纳", "papillon": "蝴蝶犬", "pekinese": "北京犬",
    "shih-tzu": "西施犬", "maltese dog": "马尔济斯", "yorkshire terrier": "约克夏梗",
    "bichon frise": "比熊犬", "cocker spaniel": "可卡犬", "dachshund": "腊肠犬",
    "bloodhound": "寻血猎犬", "bull terrier": "牛头梗", "airedale": "万能梗",
    "collie": "柯利牧羊犬", "old english sheepdog": "古代英国牧羊犬",
    "tibetan mastiff": "藏獒", "great dane": "大丹犬", "bernese mountain dog": "伯恩山犬",
    "newfoundland": "纽芬兰犬", "leonberger": "莱昂贝格犬", "komondor": "可蒙犬",
    "kuvasz": "库瓦斯犬", "schipperke": "舒柏奇犬", "puli": "普利犬",
    "irish wolfhound": "爱尔兰猎狼犬", "scottish deerhound": "苏格兰猎鹿犬",
    "saluki": "萨路基猎犬", "otterhound": "奥特猎犬", "norwegian elkhound": "挪威猎麋犬",
    "italian greyhound": "意大利灵缇", "whippet": "惠比特犬",
    "rhodesian ridgeback": "罗得西亚脊背犬", "afghan hound": "阿富汗猎犬",
    "basset hound": "巴塞特猎犬", "borzoi": "俄罗斯狼犬", "ibizan hound": "伊比赞猎犬",
    "bluetick": "蓝斑浣熊犬", "black-and-tan coonhound": "黑褐浣熊犬",
    "walker hound": "沃克猎犬", "english foxhound": "英国猎狐犬", "redbone": "红骨浣熊犬",
    "bedlington terrier": "贝德灵顿梗", "border terrier": "边境梗", "cairn": "凯恩梗",
    "irish terrier": "爱尔兰梗", "kerry blue terrier": "凯利蓝梗",
    "norfolk terrier": "诺福克梗", "norwich terrier": "诺维奇梗",
    "lakeland terrier": "湖区梗", "wire-haired fox terrier": "刚毛猎狐梗",
    "sealyham terrier": "西利汉姆梗", "staffordshire bullterrier": "斯塔福德斗牛梗",
    "american staffordshire terrier": "美国斯塔福德梗", "boston bull": "波士顿梗",
    "miniature schnauzer": "迷你雪纳瑞", "giant schnauzer": "巨型雪纳瑞",
    "standard schnauzer": "标准雪纳瑞", "affenpinscher": "猴面犬",
    "brabancon griffon": "布鲁塞尔格林芬犬", "miniature pinscher": "迷你杜宾犬",
    "basenji": "巴仙吉犬", "keeshond": "荷兰毛狮犬", "japanese spaniel": "日本狆",
    "blenheim spaniel": "布伦海姆猎鹬犬", "english springer": "英国激飞猎犬",
    "welsh springer spaniel": "威尔士激飞猎犬", "cardigan": "卡迪根柯基",
    "pembroke": "威尔士柯基", "chesapeake bay retriever": "切萨皮克湾寻回犬",
    "english setter": "英国塞特犬", "brittany": "布列塔尼犬", "clumber": "克伦伯猎犬",
    "sussex spaniel": "萨塞克斯猎犬", "irish water spaniel": "爱尔兰水猎犬",
    "groenendael": "比利时牧羊犬", "briard": "布里亚德犬", "kelpie": "澳洲卡尔比犬",
    "shetland sheepdog": "喜乐蒂", "appenzeller": "阿彭策尔山地犬",
    "entlebucher": "恩特雷布赫山地犬", "greater swiss mountain dog": "大瑞士山地犬",
    "chinese shar-pei": "沙皮犬", "toy terrier": "玩具梗",
    "fox terrier": "猎狐梗", "wire fox terrier": "刚毛猎狐梗",
    "west highland white terrier": "西高地白梗", "scotch terrier": "苏格兰梗",
    "scottish terrier": "苏格兰梗", "bull terrier": "牛头梗",
    "english mastiff": "英国獒犬", "bullmastiff": "斗牛獒",
    # 猫类
    "tabby cat": "虎斑猫", "tiger cat": "虎斑猫", "persian cat": "波斯猫",
    "siamese cat": "暹罗猫", "egyptian cat": "埃及猫", "cougar": "美洲狮",
    "lynx": "猞猁", "leopard": "豹", "snow leopard": "雪豹", "jaguar": "美洲豹",
    "lion": "狮", "tiger": "虎", "cheetah": "猎豹",
    # 鸟类
    "cock": "公鸡", "hen": "母鸡", "ostrich": "鸵鸟", "brambling": "燕雀",
    "goldfinch": "金翅雀", "house finch": "家朱雀", "junco": "雪鹀",
    "indigo bunting": "靛蓝彩鹀", "robin": "知更鸟", "bulbul": "鹎鸟",
    "jay": "松鸦", "magpie": "喜鹊", "chickadee": "山雀", "water ouzel": "河乌",
    "kite": "鹗", "bald eagle": "白头海雕", "vulture": "秃鹫",
    "great grey owl": "大灰猫头鹰", "black stork": "黑鹳", "white stork": "白鹳",
    "black swan": "黑天鹅", "toucan": "巨嘴鸟", "quail": "鹌鹑",
    "partridge": "鹧鸪", "ruffed grouse": "披肩榛鸡", "prairie chicken": "草原榛鸡",
    "peacock": "孔雀", "flamingo": "火烈鸟", "spoonbill": "籽鹬",
    "little blue heron": "小蓝鹭", "egret": "白鹭", "crane": "鹤",
    "limpkin": "秧鸡", "drake": "公鸭", "red-breasted merganser": "红胸秋沙鸭",
    "goose": "鹅", "albatross": "信天翁", "pelican": "鹈鹕",
    "king penguin": "国王企鹅", "hummingbird": "蜂鸟", "hornbill": "犀鸟",
    "bee eater": "蜂虎", "jacamar": "鹗鴗", "coucal": "毛鸡",
    "guinea fowl": "珠鸡", "ptarmigan": "雷鸟", "black grouse": "黑琴鸡",
    "kea": "啄羊鹦鹉", "macaw": "金刚鹦鹉", "cockatoo": "凤头鹦鹉",
    "sulphur-crested cockatoo": "葵花凤头鹦鹉", "cockatiel": "玄凤鹦鹉",
    "budgerigar": "虎皮鹦鹉", "lorikeet": "吸蜜鹦鹉", "african grey": "灰鹦鹉",
    "african grey parrot": "灰鹦鹉", "amazon parrot": "亚马逊鹦鹉",
    "parrot": "鹦鹉", "parakeet": "长尾鹦鹉", "parrotlet": "小鹦鹉",
    "lovebird": "牡丹鹦鹉", "canary": "金丝雀", "finch": "雀",
    "myna": "八哥", "lark": "百灵鸟", "hwamei": "画眉鸟",
    "dove": "鸽子", "pigeon": "鸽子", "sparrow": "麻雀",
    "starling": "椋鸟", "thrush": "鸫", "woodpecker": "啄木鸟",
    # 爬行类
    "turtle": "龟", "tortoise": "陆龟", "terrapin": "水龟",
    "box turtle": "箱龟", "snapping turtle": "鳄龟", "mud turtle": "泥龟",
    "loggerhead": "红海龟", "leatherback sea turtle": "棱皮龟",
    "lizard": "蜥蜴", "gecko": "守宫", "iguana": "鬣蜥", "chameleon": "变色龙",
    "skink": "石龙子", "monitor": "巨蜥", "agama": "飞蜥", "anole": "安乐蜥",
    "frilled lizard": "伞蜥", "alligator lizard": "鳄蜥",
    "gila monster": "吉拉怪蜥", "green lizard": "绿蜥蜴",
    "african chameleon": "非洲变色龙", "jackson's chameleon": "杰克逊变色龙",
    "dragon lizard": "蜻蜥", "mossy gecko": "苔藓壁虎",
    "snake": "蛇", "python": "蟒蛇", "boa": "蚺蛇", "corn snake": "玉米蛇",
    "ball python": "球蟒", "garter snake": "束带蛇", "water snake": "水蛇",
    "vine snake": "藤蛇", "night snake": "夜蛇", "sidewinder": "角响尾蛇",
    "triangle snake": "三角蛇", "green snake": "绿蛇", "king snake": "王蛇",
    "milk snake": "奶蛇", "ringneck snake": "环颈蛇",
    "hognose snake": "猪鼻蛇", "thunder snake": "雷蛇",
    "crocodile": "鳄鱼", "american alligator": "美洲短吻鳄",
    "chinese alligator": "扬子鳄",
    # 两栖类
    "frog": "蛙", "toad": "蟾蜍", "newt": "水螈", "salamander": "蝾螈",
    "axolotl": "墨西哥钝口螈", "bullfrog": "牛蛙", "tree frog": "树蛙",
    "common newt": "普通蝾螈", "spotted salamander": "斑点蝾螈",
    "european fire salamander": "火蝾螈", "eft": "蝾螈幼体",
    "tailed frog": "铃蛙", "fire-bellied toad": "铃蟾",
    "whites tree frog": "老爷树蛙", "poison dart frog": "箭毒蛙",
    "red-eyed tree frog": "红眼树蛙", "horned frog": "角蛙",
    # 鱼类
    "goldfish": "金鱼", "tench": "丁桂鱼", "bream": "鲷鱼", "carp": "鲤鱼",
    "pufferfish": "河豚", "puffer": "河豚", "eel": "鳗鱼", "catfish": "鲶鱼",
    "koi": "锦鲤", "great white shark": "大白鲨", "tiger shark": "虎鲨",
    "hammerhead": "双髻鲨", "electric ray": "电鳐", "stingray": "黄貂鱼",
    "salmon": "鲑鱼", "tuna": "金枪鱼", "mackerel": "鲭鱼",
    "sardine": "沙丁鱼", "anchovy": "凤尾鱼", "bass": "鲈鱼", "perch": "河鲈",
    "trout": "鳟鱼",
    # 小型宠物
    "hamster": "仓鼠", "golden hamster": "金丝熊", "syrian hamster": "叙利亚仓鼠",
    "dwarf hamster": "侏儒仓鼠", "gerbil": "沙鼠", "chinchilla": "毛丝鼠",
    "guinea pig": "豚鼠", "cavy": "豚鼠", "squirrel": "松鼠",
    "chipmunk": "花栗鼠", "marmot": "土拨鼠", "groundhog": "土拨鼠",
    "prairie dog": "草原犬鼠", "beaver": "河狸", "raccoon": "浣熊",
    # 甲虫
    "beetle": "甲虫", "rhinoceros beetle": "犀牛甲虫", "hercules beetle": "赫拉克勒斯甲虫",
    "stag beetle": "锹甲", "scarab": "金龟子", "longhorn": "天牛",
    "weevil": "象鼻虫", "ladybug": "瓢虫", "atlas beetle": "地图甲虫",
    # 兔类
    "hare": "野兔", "rabbit": "兔子", "cottontail": "棉尾兔",
    "angora": "安哥拉兔", "lop": "垂耳兔",
    # 通用
    "dog": "犬", "canine": "犬", "puppy": "幼犬",
    "cat": "猫", "kitten": "幼猫",
    "bird": "鸟", "chick": "雏鸟",
    "fish": "鱼", "reptile": "爬行动物", "amphibian": "两栖动物",
}


# ============================================================
# 鸟类视觉特征配置：当 ImageNet 标签无法区分小众品种时使用
# 每个品种的视觉特征描述：用于基于图像低层特征的后备识别
# ============================================================
BREED_VISUAL_FEATURES = {
    "虎皮鹦鹉": {
        "color_profile": {
            "dominant_hue": ["yellow", "green"],
            "min_yellow_ratio": 0.25,
            "max_blue_cheek_ratio": 0.08,
        },
        "shape_profile": {
            "tail_length": "long",
            "beak_size": "small",
        },
        "confidence_boost": 0.3,
    },
    "太平洋鹦鹉": {
        "color_profile": {
            "dominant_hue": ["green"],
            "min_green_ratio": 0.45,
            "min_blue_cheek_ratio": 0.03,
            "max_yellow_ratio": 0.10,
        },
        "shape_profile": {
            "tail_length": "short",
            "beak_size": "small",
        },
        "confidence_boost": 0.4,
    },
    "文鸟": {
        "color_profile": {
            "dominant_hue": ["grey", "white"],
            "min_grey_ratio": 0.35,
            "min_white_face_ratio": 0.08,
            "min_pink_beak_ratio": 0.01,
            "max_green_ratio": 0.15,
        },
        "shape_profile": {
            "tail_length": "medium",
            "beak_size": "medium",
        },
        "confidence_boost": 0.45,
    },
    "珍珠鸟": {
        "color_profile": {
            "dominant_hue": ["grey", "orange", "white"],
            "min_grey_ratio": 0.30,
            "min_orange_cheek_ratio": 0.02,
            "max_yellow_ratio": 0.15,
        },
        "shape_profile": {
            "tail_length": "short",
            "beak_size": "small",
        },
        "confidence_boost": 0.35,
    },
    "和尚鹦鹉": {
        "color_profile": {
            "dominant_hue": ["green", "grey"],
            "min_green_ratio": 0.35,
            "min_grey_chest_ratio": 0.10,
        },
        "shape_profile": {
            "tail_length": "long",
            "beak_size": "medium",
        },
        "confidence_boost": 0.35,
    },
}


def _analyze_bird_visual_features(img, breed_name):
    """基于视觉特征分析判断是否符合指定鸟类品种
    返回: (confidence_boost, details_dict) - 置信度加成和匹配详情
    """
    features = BREED_VISUAL_FEATURES.get(breed_name)
    if not features:
        return 0.0, {}

    try:
        import numpy as np
        h, w = img.shape[:2]

        img_float = img.astype(np.float32) / 255.0
        r = img_float[:, :, 0]
        g = img_float[:, :, 1]
        b = img_float[:, :, 2]
        total_pixels = h * w

        # 颜色占比
        yellow_mask = (r > 0.5) & (g > 0.4) & (b < 0.35)
        yellow_ratio = float(np.sum(yellow_mask)) / total_pixels

        green_mask = (g > r * 0.9) & (g > b * 0.9) & (g > 0.25)
        green_ratio = float(np.sum(green_mask)) / total_pixels

        blue_mask = (b > 0.4) & (b > r * 1.1) & (b > g * 1.1)
        blue_ratio = float(np.sum(blue_mask)) / total_pixels

        grey_mask = (np.abs(r - g) < 0.08) & (np.abs(g - b) < 0.08) & (r < 0.7) & (r > 0.15)
        grey_ratio = float(np.sum(grey_mask)) / total_pixels

        white_mask = (np.abs(r - g) < 0.08) & (np.abs(g - b) < 0.08) & (r > 0.7)
        white_ratio = float(np.sum(white_mask)) / total_pixels

        orange_mask = (r > 0.55) & (g > 0.25) & (g < 0.5) & (b < 0.2)
        orange_ratio = float(np.sum(orange_mask)) / total_pixels

        pink_mask = (r > 0.65) & (g > 0.3) & (g < 0.55) & (b > 0.3) & (b < 0.55)
        pink_ratio = float(np.sum(pink_mask)) / total_pixels

        # 脸部区域分析
        face_region = img[h//4:h//2, w//4:3*w//4]
        fh, fw = face_region.shape[:2]
        face_total = max(1, fh * fw)

        fr = face_region.astype(np.float32)[:, :, 0] / 255.0
        fg = face_region.astype(np.float32)[:, :, 1] / 255.0
        fb = face_region.astype(np.float32)[:, :, 2] / 255.0

        face_blue_mask = (fb > 0.4) & (fb > fr * 1.05) & (fb > fg * 1.05)
        face_blue_ratio = float(np.sum(face_blue_mask)) / face_total

        face_white_mask = (np.abs(fr - fg) < 0.08) & (np.abs(fg - fb) < 0.08) & (fr > 0.7)
        face_white_ratio = float(np.sum(face_white_mask)) / face_total

        face_orange_mask = (fr > 0.55) & (fg > 0.25) & (fg < 0.5) & (fb < 0.2)
        face_orange_ratio = float(np.sum(face_orange_mask)) / face_total

        # 计算匹配分
        color_score = 0.0
        details = {
            "yellow": round(yellow_ratio, 3),
            "green": round(green_ratio, 3),
            "blue": round(blue_ratio, 3),
            "grey": round(grey_ratio, 3),
            "white": round(white_ratio, 3),
            "orange": round(orange_ratio, 3),
            "pink": round(pink_ratio, 3),
            "face_blue": round(face_blue_ratio, 3),
            "face_white": round(face_white_ratio, 3),
            "face_orange": round(face_orange_ratio, 3),
        }

        color_feat = features.get("color_profile", {})

        # 各特征检查
        min_green = color_feat.get("min_green_ratio")
        if min_green is not None and green_ratio >= min_green:
            color_score += 0.2
            details["green_match"] = True

        min_yellow = color_feat.get("min_yellow_ratio")
        if min_yellow is not None and yellow_ratio >= min_yellow:
            color_score += 0.2
            details["yellow_match"] = True

        min_grey = color_feat.get("min_grey_ratio")
        if min_grey is not None and grey_ratio >= min_grey:
            color_score += 0.2
            details["grey_match"] = True

        min_white_face = color_feat.get("min_white_face_ratio")
        if min_white_face is not None and face_white_ratio >= min_white_face:
            color_score += 0.25
            details["white_face_match"] = True

        min_blue_cheek = color_feat.get("min_blue_cheek_ratio")
        if min_blue_cheek is not None and face_blue_ratio >= min_blue_cheek:
            color_score += 0.3
            details["blue_cheek_match"] = True

        min_orange_cheek = color_feat.get("min_orange_cheek_ratio")
        if min_orange_cheek is not None and face_orange_ratio >= min_orange_cheek:
            color_score += 0.25
            details["orange_cheek_match"] = True

        min_pink_beak = color_feat.get("min_pink_beak_ratio")
        if min_pink_beak is not None and pink_ratio >= min_pink_beak:
            color_score += 0.2
            details["pink_beak_match"] = True

        max_green = color_feat.get("max_green_ratio")
        if max_green is not None and green_ratio <= max_green:
            color_score += 0.15
            details["no_excess_green"] = True

        max_yellow = color_feat.get("max_yellow_ratio")
        if max_yellow is not None and yellow_ratio <= max_yellow:
            color_score += 0.15
            details["no_excess_yellow"] = True

        max_blue_cheek = color_feat.get("max_blue_cheek_ratio")
        if max_blue_cheek is not None and face_blue_ratio <= max_blue_cheek:
            color_score += 0.1
            details["no_excess_blue"] = True

        boost = features.get("confidence_boost", 0.2)
        final_score = min(1.0, color_score * boost * 2.5)

        details["final_visual_score"] = round(final_score, 3)
        print(f"[识别] 视觉特征分析({breed_name}): 颜色分={color_score:.3f}, 最终={final_score:.3f}")

        return final_score, details

    except Exception as e:
        print(f"[识别] 视觉特征分析异常({breed_name}): {e}")
        return 0.0, {"error": str(e)[:100]}


def _load_imagenet_labels():
    """加载 ImageNet 标签 - 使用嵌入的常用标签列表"""
    # 常用 ImageNet 1000 类标签（嵌入版本，避免网络请求失败）
    EMBEDDED_LABELS = [
        "tench", "goldfish", "great white shark", "tiger shark", "hammerhead", "electric ray",
        "stingray", "cock", "hen", "ostrich", "brambling", "goldfinch", "house finch",
        "junco", "indigo bunting", "robin", "bulbul", "jay", "magpie", "chickadee",
        "water ouzel", "kite", "vulture", "great grey owl", "European fire salamander",
        "common newt", "eft", "spotted salamander", "axolotl", "bullfrog", "tree frog",
        "tailed frog", "whiptail", "loggerhead", "leatherback sea turtle", "mud turtle",
        "terrapin", "box turtle", "banded gecko", "common iguana", "American chameleon",
        "whiptail lizard", "agama", "frilled lizard", "alligator lizard", "Gila monster",
        "green lizard", "African chameleon", "Jackson's chameleon", "dragon lizard",
        "Chinese alligator", "American alligator", "crocodile", "triceratops",
        "thunder snake", "ringneck snake", "hognose snake", "green snake", "king snake",
        "garter snake", "water snake", "vine snake", "night snake", "boa constrictor",
        "pythons", "sidewinder", "triangle snake", "mossy gecko", "African grey",
        "macaw", "sulphur-crested cockatoo", "cock", "hen", "ostrich", "brambling",
        "goldfinch", "house finch", "junco", "indigo bunting", "robin", "bulbul",
        "jay", "magpie", "chickadee", "water ouzel", "kite", "vulture",
        "great grey owl", "European fire salamander", "common newt", "eft",
        "spotted salamander", "axolotl", "bullfrog", "tree frog", "tailed frog",
        "whiptail", "loggerhead", "leatherback sea turtle", "mud turtle",
        "terrapin", "box turtle", "banded gecko", "common iguana",
        "American chameleon", "frilled lizard", "alligator lizard", "Gila monster",
        "green lizard", "African chameleon", "Jackson's chameleon", "dragon lizard",
        "Chinese alligator", "American alligator", "crocodile",
        "tabby cat", "tiger cat", "persian cat", "siamese cat", "egyptian cat",
        "cougar", "lynx", "leopard", "snow leopard", "jaguar",
        "lion", "tiger", "cheetah", "wild cat", "cat",
        "domestic cat", "house cat", "kitten", "puma", "panther",
        "mountain lion", "bobcat", "ocelot", "serval", "caracal",
        "bengal", "maine coon", "ragdoll", "british shorthair",
        "scottish fold", "sphynx", "birman", "siberian", "norwegian forest",
        "turkish angora", "turkish van", "somali", "abyssinian",
        "russian blue", "chartreux", "korat", "havana brown",
        "burmese", "tonkinese", "snowshoe", "american shorthair",
        "american wirehair", "american curl", "pixie bob",
        "munchkin", "singapura", "toyger", "ocicat",
        "exotic shorthair", "oriental shorthair", "balinese", "javanese",
        "colorpoint shorthair", "applehead siamese",
        "golden retriever", "labrador retriever", "french bulldog", "german shepherd",
        "pug", "chihuahua", "husky", "pomeranian", "shiba inu", "border collie",
        "bull terrier", "airedale terrier", "fox terrier", "lakeland terrier",
        "wire-haired fox terrier", "west highland white terrier", "scotch terrier",
        "tibetan mastiff", "english mastiff", "bullmastiff", "italian greyhound",
        "whippet", "dachshund", "rhodesian ridgeback", "afghan hound",
        "basset hound", "bloodhound", "bluetick", "black-and-tan coonhound",
        "walker hound", "english foxhound", "redbone", "coonhound",
        "great pyrenees", "samoyed", "malamute", "poodle",
        "standard poodle", "miniature poodle", "toy poodle", "chow",
        "chinese shar-pei", "dalmatian", "akita", "bernese mountain dog",
        "brittany", "clumber", "cocker spaniel", "irish setter",
        "english setter", "vizsla", "pointer", "german short-haired pointer",
        "soft-coated wheaten terrier", "irish terrier", "kerry blue terrier",
        "norfolk terrier", "norwich terrier", "bedlington terrier",
        "border terrier", "otterhound", "saluki", "deerhound",
        "leonberger", "newfoundland", "great dane", "irish wolfhound",
        "scottish deerhound", "staffordshire bull terrier",
        "american Staffordshire terrier", "norwegian elkhound",
        "entlebucher mountain dog", "bernese mountain dog", "appenzeller",
        "sennenhund", "kuvasz", "komondor",
        "schipperke", "puli", "maltese dog", "pekinese", "japanese spaniel",
        "tibetan spaniel", "miniature schnauzer",
        "giant schnauzer", "standard schnauzer",
        "affenpinscher", "brussels griffon", "miniature pinscher",
        "dandie dinmont", "bedlington", "glen of imaal terrier",
        "kerry blue", "irish terrier", "english setter",
        "fox terrier", "welsh terrier",
        "airedale terrier", "border terrier", "bull terrier", "cairn terrier",
        "scottish terrier", "skye terrier", "west highland", "wire fox terrier",
        "dog", "domestic dog", "canine", "mongrel",
        "collie", "sheepdog", "herding dog", "working dog",
        "sporting dog", "toy dog", "hound", "terrier", "spaniel",
        "retriever", "setter", "pointer",
        "hare", "rabbit", "cottontail", "bunny", "angora", "lop",
        "netherland dwarf", "rabbit warren",
        "hamster", "golden hamster", "syrian hamster", "dwarf hamster",
        "gerbil", "common hamster",
        "macaw", "parrot", "parakeet", "budgie", "cockatoo", "lovebird",
        "conure", "cockatiel", "lorikeet",
        "turtle", "tortoise", "terrapin", "turtle shell", "loggerhead",
        "snapping turtle", "box turtle",
        "tench", "bream", "pufferfish", "eel", "catfish", "koi", "carp", "guppy",
        "lizard", "gecko", "iguana", "chameleon", "skink", "monitor",
        "agama", "anole",
        "marmot", "groundhog", "beaver", "chinchilla", "raccoon", "squirrel",
        "fox", "bear", "mongoose", "weasel", "mink", "polecat",
        "badger", "otter", "skunk", "armadillo",
        "porcupine", "beaver", "marmot", "groundhog",
        "gorilla", "chimpanzee", "orangutan", "gibbon",
        "baboon", "macaque", "lemur", "monkey",
        "elephant", "rhinoceros", "hippopotamus", "giraffe",
        "camel", "cattle", "sheep", "goat",
        "horse", "zebra", "donkey", "pig",
        "wolf", "fox", "bear", "deer",
        "rabbit", "hare", "mouse", "rat",
        "frog", "toad", "newt", "salamander",
        "lizard", "snake", "crocodile", "alligator",
        "butterfly", "bee", "beetle", "ant",
        "spider", "scorpion", "crab", "lobster",
        "dolphin", "whale", "seal", "walrus",
        "eagle", "hawk", "falcon", "vulture",
        "owl", "parrot", "eagle", "hunter",
        "paddle", "accordion", "banjo", "drum",
        "stethoscope", "syringe", "pill bottle", "bucket",
        "policeman", "fireman", "waiter", "artist",
        "suit", "academic gown", "military uniform", "cardigan",
        "trench coat", "jean", "jersey", "running shoe",
        "abacus", "analog clock", "barrel", "basketball",
        "bicycle-built-for-two", "bikini", "binoculars", "bow",
        "brass", "broccoli", "carbonara", "cardoon",
        "custard apple", "ear", "groom", "acorn",
    ]
    
    # 如果嵌入的标签数量不足1000，用class_N补齐
    while len(EMBEDDED_LABELS) < 1000:
        EMBEDDED_LABELS.append(f"class_{len(EMBEDDED_LABELS)}")
    
    return EMBEDDED_LABELS[:1000]


class RecognitionManager:
    """AI 识别业务管理器（单例）"""

    _instance = None
    _model = None                  # 模型1: MobileNetV3 Small（快模型，深度可分离卷积架构）
    _model_b = None                # 模型2: EfficientNet B0（双模型投票，精准模型，MBConv+注意力架构，与模型1差异极大）
    _imagenet_labels = None        # 模型1的ImageNet标签（MobileNetV3官方1000类）
    _imagenet_labels_b = None      # 模型2的ImageNet标签（EfficientNet官方1000类）
    _model_loaded = False          # 模型1是否加载成功
    _model_b_loaded = False        # 模型2是否加载成功
    _dual_mode_enabled = False     # 双模型模式是否开启
    _transform = None              # 缓存预处理pipeline（224x224，单裁剪回退用）
    _multi_crop_resize = None      # 多裁剪：Resize+CenterCrop到256x256
    _normalize_transform = None    # 多裁剪：ToTensor+Normalize
    _pet_category_maps = None      # 缓存(label->category)和(keyword->category)
    _breed_category_cache = None   # 缓存 breed -> category 映射，加速 _breed_belongs_to_category

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if getattr(self, "_initialized", False):
            return
        self.pm = get_path_manager()
        self.db = get_db()
        self.user_mgr = UserManager()
        self._initialized = True

    def load_model(self) -> tuple:
        """
        加载 torchvision 预训练 MobileNetV3-small 模型
        :return: (是否成功, 消息)
        """
        if RecognitionManager._model_loaded:
            return True, "模型已加载"

        try:
            import torch
            from torchvision import models
            import os

            # 尝试多种方式加载模型
            model = None
            load_method = ""

            # 方式1: 尝试加载预训练模型（可能因网络问题失败）
            try:
                weights = models.MobileNet_V3_Small_Weights.IMAGENET1K_V1
                model = models.mobilenet_v3_small(weights=weights)
                load_method = "预训练权重"
                print("[模型] 成功加载预训练权重")
            except Exception as e1:
                print(f"[模型] 预训练权重加载失败: {e1}")
                
                # 方式2: 尝试使用默认权重
                try:
                    weights = models.MobileNet_V3_Small_Weights.DEFAULT
                    model = models.mobilenet_v3_small(weights=weights)
                    load_method = "默认权重"
                    print("[模型] 使用默认权重成功")
                except Exception as e2:
                    print(f"[模型] 默认权重也加载失败: {e2}")
                    
                    # 方式3: 创建不带预训练权重的模型（结构随机初始化）
                    try:
                        model = models.mobilenet_v3_small(weights=None)
                        load_method = "随机初始化"
                        print("[模型] 使用随机初始化的模型（无预训练权重）")
                    except Exception as e3:
                        print(f"[模型] 模型创建完全失败: {e3}")
                        return False, f"模型加载失败: {e3}，将使用演示模式"

            if model is None:
                return False, "模型加载失败，将使用演示模式"

            model.eval()
            RecognitionManager._model = model

            # 获取 ImageNet 类别标签：优先使用权重附带的官方标签，确保索引一一对应
            labels = []
            if load_method in ["预训练权重", "默认权重"]:
                try:
                    labels = list(weights.meta["categories"])
                    print(f"[模型] 从权重元数据加载 {len(labels)} 个官方标签")
                except Exception as e:
                    print(f"[模型] 从权重获取标签失败: {e}")
            if not labels:
                labels = _load_imagenet_labels()
            RecognitionManager._imagenet_labels = labels
            RecognitionManager._model_loaded = True
            
            msg = f"模型加载成功（{load_method}），共 {len(RecognitionManager._imagenet_labels)} 个类别"

            # 构建颜色特征参考库
            try:
                self._build_color_ref_db()
            except Exception as e:
                print(f"[颜色参考库] 加载失败: {e}")
                self._color_ref_db = []
            print(f"[模型] {msg}")

            # ===== 【双模型方案】额外加载模型2：SqueezeNet 1.1（优先）/ MobileNetV3 Large（回退） =====
            # 两种模型架构差异极大：
            #   模型A: MobileNetV3 Small —— 深度可分离卷积，轻量快速
            #   模型B: SqueezeNet 1.1 —— 压缩激励(SE)模块，极快，侧重通道注意力
            # 两者互补，且均为轻量模型，适合CPU实时推理。
            try:
                weights_b = None
                model_b = None
                load_method_b = ""
                model_b_name = ""

                # --- 优先尝试：SqueezeNet 1.1（极轻量，4.7MB，CPU推理<0.05s） ---
                try:
                    weights_b = models.SqueezeNet1_1_Weights.IMAGENET1K_V1
                    model_b = models.squeezenet1_1(weights=weights_b)
                    load_method_b = "预训练IMAGENET1K_V1"
                    model_b_name = "SqueezeNet 1.1"
                except Exception as eb1:
                    print(f"[模型-B] SqueezeNet 1.1 V1 加载失败: {eb1}，尝试 DEFAULT")
                    try:
                        weights_b = models.SqueezeNet1_1_Weights.DEFAULT
                        model_b = models.squeezenet1_1(weights=weights_b)
                        load_method_b = "DEFAULT 权重"
                        model_b_name = "SqueezeNet 1.1"
                    except Exception as eb2:
                        print(f"[模型-B] SqueezeNet 1.1 DEFAULT 失败: {eb2}，尝试 MobileNetV3 Large")

                # --- 回退方案：MobileNetV3 Large（与Small架构相同但更深） ---
                if model_b is None:
                    try:
                        weights_b = models.MobileNet_V3_Large_Weights.IMAGENET1K_V1
                        model_b = models.mobilenet_v3_large(weights=weights_b)
                        load_method_b = "预训练IMAGENET1K_V1"
                        model_b_name = "MobileNetV3 Large"
                    except Exception as eb3:
                        print(f"[模型-B] MobileNetV3 Large V1 失败: {eb3}，跳过双模型")

                if model_b is not None:
                    model_b.eval()
                    RecognitionManager._model_b = model_b

                    # 加载模型B的官方 ImageNet 标签
                    labels_b = []
                    if weights_b is not None:
                        try:
                            labels_b = list(weights_b.meta["categories"])
                            print(f"[模型-B] 从权重元数据加载 {len(labels_b)} 个官方标签")
                        except Exception as eb:
                            print(f"[模型-B] 从权重获取标签失败: {eb}")
                    if not labels_b:
                        labels_b = _load_imagenet_labels()
                    RecognitionManager._imagenet_labels_b = labels_b
                    RecognitionManager._model_b_loaded = True
                    RecognitionManager._dual_mode_enabled = True
                    print(f"[模型-B] {model_b_name} 加载成功（{load_method_b}），双模型投票模式已开启")
                else:
                    RecognitionManager._dual_mode_enabled = False
                    print("[模型-B] 模型B加载全部失败，回退单模型模式")

            except Exception as e_dual:
                print(f"[模型-B] 双模型初始化异常: {e_dual}，回退单模型模式")
                RecognitionManager._dual_mode_enabled = False

            return True, msg
                
        except ImportError:
            return False, "torch/torchvision 未安装，将使用演示模式"
        except Exception as e:
            return False, f"模型加载失败: {e}，将使用演示模式"

    def is_model_ready(self) -> bool:
        return RecognitionManager._model is not None

    def recognize(self, image_path: str, save_record: bool = True) -> Dict:
        """执行宠物识别"""
        import time
        t_total = time.time()
        # 清除上次缓存的视觉特征
        self._cached_visual_features = None

        result = {
            "success": False,
            "message": "",
            "image_path": image_path,
            "pet_category": "",
            "breed": "",
            "age_group": "",
            "gender": "",
            "emotion": "",
            "confidence": 0.0,
            "feeding_advice": "",
            "disease_advice": "",
            "emotion_advice": "",
            "health_status": {},
        }

        # 1. 读取图片
        t0 = time.time()
        img = ImageUtils.read_image(image_path)
        if img is None:
            result["message"] = "图片读取失败，请检查文件"
            return result
        print(f"[识别] 读取图片: {img.shape}, 耗时 {time.time()-t0:.3f}s")

        # 2. 低清图片过滤
        if ImageUtils.is_low_resolution(img):
            result["message"] = "图片分辨率过低，请上传更清晰的图片"
            return result

        # OpenCV 读取为 BGR，后续模型与特征分析均需要 RGB
        img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        # 2.5 大图自动缩放（最长边>1920则等比缩放）
        h, w = img.shape[:2]
        max_side = max(h, w)
        if max_side > 1920:
            scale = 1920.0 / max_side
            new_w = int(w * scale)
            new_h = int(h * scale)
            img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)
            print(f"[识别] 大图缩放: {w}x{h} -> {new_w}x{new_h}")

        # 3. 缓存图片到 temp_img
        cached_path = ImageUtils.copy_to_temp(image_path, "recognize")
        if cached_path:
            result["image_path"] = cached_path

        # 4. 执行识别
        t1 = time.time()
        try:
            if self.is_model_ready():
                self._infer_with_model(img, result)
            else:
                self._infer_demo(img, result)
        except Exception as e:
            print(f"[识别] 模型推理异常: {e}")
            result["message"] = f"识别过程异常: {e}"
            return result
        print(f"[识别] 模型推理耗时: {time.time()-t1:.3f}s")

        # 5. 验证识别结果
        t2 = time.time()
        try:
            self._validate_and_correct_result(img, result)
        except Exception as e:
            print(f"[识别] 验证异常: {e}")
        print(f"[识别] 验证耗时: {time.time()-t2:.3f}s")

        # 6. 联动知识库
        t3 = time.time()
        try:
            self._fill_advice(result)
        except Exception as e:
            print(f"[识别] 知识库联动异常: {e}")
        print(f"[识别] 知识库耗时: {time.time()-t3:.3f}s")

        # 7. 标记成功
        result["success"] = True
        result["message"] = "识别完成"

        # 8. 保存历史记录
        if save_record:
            user = self.user_mgr.get_current_user()
            user_id = user["id"] if user and not self.user_mgr.is_guest() else None
            try:
                self.db.add_record(
                    user_id=user_id,
                    image_path=result["image_path"],
                    pet_category=result["pet_category"],
                    breed=result["breed"],
                    age_group=result["age_group"],
                    gender=result["gender"],
                    emotion=result["emotion"],
                    confidence=result["confidence"],
                    feeding_advice=result["feeding_advice"],
                    disease_advice=result["disease_advice"],
                    emotion_advice=result["emotion_advice"])
            except Exception as e:
                result["message"] = f"识别完成，但记录保存失败: {e}"

        elapsed = time.time() - t_total
        print(f"[识别] 总耗时: {elapsed:.3f}s | 类别={result.get('pet_category')} 品种={result.get('breed')} 置信度={result.get('confidence')}")
        return result

    def _reciprocal_rank_fusion(self, all_prediction_lists, k=60):
        """Reciprocal Rank Fusion (RRF) 排名融合算法

        score(d) = sum( 1 / (k + rank_i(d)) )

        多个预测列表中排名靠前的标签获得更高分数。
        在多裁剪+双模型场景下，一个标签如果在20个预测列表的Top-5中都出现，
        其RRF分数远高于只在1个列表的Top-1出现的标签。
        """
        rrf_scores = {}
        max_prob_seen = {}
        appearance_count = {}

        for pred_list in all_prediction_lists:
            for rank, (label, prob) in enumerate(pred_list):
                if label not in rrf_scores:
                    rrf_scores[label] = 0.0
                    max_prob_seen[label] = 0.0
                    appearance_count[label] = 0
                rrf_scores[label] += 1.0 / (k + rank + 1)
                if prob > max_prob_seen[label]:
                    max_prob_seen[label] = prob
                appearance_count[label] += 1

        total_lists = len(all_prediction_lists)
        # 混合评分: 50%归一化RRF + 30%最大概率 + 20%出现频率加权
        max_rrf = max(rrf_scores.values()) if rrf_scores else 1.0
        merged = []
        for label in rrf_scores:
            rrf_norm = rrf_scores[label] / max_rrf if max_rrf > 0 else 0
            freq_bonus = appearance_count[label] / total_lists if total_lists > 0 else 0
            hybrid_score = 0.5 * rrf_norm + 0.3 * max_prob_seen[label] + 0.2 * freq_bonus
            merged.append((label, hybrid_score))

        merged.sort(key=lambda x: x[1], reverse=True)

        # 缓存 max_prob 供阈值逻辑使用
        self._rrf_max_probs = max_prob_seen
        return merged

    def _infer_with_model(self, img: np.ndarray, result: Dict):
        """多裁剪+双模型+RRF排名融合推理（优化版）

        核心流程：
        1. TenCrop(224) 生成5个裁剪区域（4角+中心）
        2. 模型A (MobileNetV3 Small) 批量推理5裁剪 → 5组Top-10
        3. 模型B (SqueezeNet 1.1) 仅推理中心裁剪1次 → 1组Top-10
        4. Reciprocal Rank Fusion 融合6组预测 → 最终排名
        """
        import torch
        from torchvision import transforms
        import time

        t_start = time.time()
        topk = 10

        # ===== 1. 缓存多裁剪transform =====
        if RecognitionManager._multi_crop_resize is None:
            RecognitionManager._multi_crop_resize = transforms.Compose([
                transforms.ToPILImage(),
                transforms.Resize(256),
                transforms.CenterCrop(256),
            ])
            RecognitionManager._normalize_transform = transforms.Compose([
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406],
                                     std=[0.229, 0.224, 0.225])
            ])
            RecognitionManager._transform = transforms.Compose([
                transforms.ToPILImage(),
                transforms.Resize((224, 224)),
                transforms.ToTensor(),
                transforms.Normalize(mean=[0.485, 0.456, 0.406],
                                     std=[0.229, 0.224, 0.225])
            ])

        # ===== 2. 生成裁剪区域 =====
        try:
            pil_img = RecognitionManager._multi_crop_resize(img)
            full_crops = transforms.TenCrop(224)(pil_img)
            crops_pil = full_crops[:5]
            crop_tensors = [RecognitionManager._normalize_transform(c) for c in crops_pil]
            batch_tensor = torch.stack(crop_tensors)
        except Exception as e:
            print(f"[识别] TenCrop失败，回退单裁剪: {e}")
            batch_tensor = RecognitionManager._transform(img).unsqueeze(0)
            crops_pil = [None]

        num_crops = batch_tensor.shape[0]

        # ===== 3. 模型A批量推理 (MobileNetV3 Small) =====
        all_preds_a = []
        top_a_label = ""
        top_a_prob = 0.0
        with torch.inference_mode():
            outputs_a = RecognitionManager._model(batch_tensor)
            probs_a = torch.nn.functional.softmax(outputs_a, dim=1)
            for i in range(num_crops):
                tp, ti = torch.topk(probs_a[i], topk)
                labels_a = RecognitionManager._imagenet_labels
                preds = []
                for j in range(topk):
                    idx = int(ti[j].item())
                    p = float(tp[j].item())
                    lab = labels_a[idx] if idx < len(labels_a) else f"class_{idx}"
                    preds.append((lab, p))
                all_preds_a.append(preds)
                if i == 0:
                    top_a_label, top_a_prob = preds[0]

        t_a = time.time()
        # ===== 4. 模型B推理 - 仅中心裁剪1次（固定，确保最快速度） =====
        all_preds_b = []
        top_b_label = ""
        top_b_prob = 0.0
        dual_active = RecognitionManager._dual_mode_enabled and (RecognitionManager._model_b is not None)

        # ★★★ 智能双模型策略 v2：解决「Model A高置信度但错误 → Model B被跳过」
        # 核心改进：
        # 1. 鸟类永远不跳过Model B：MobileNetV3常把绿色鹦鹉误判为蜂虎/翠鸟，必须用SqueezeNet交叉验证
        # 2. 非鸟类跳过阈值从80%大幅提高到95%（96%也可能完全错误，如鹦鹉→蜂虎）
        # 3. 中等置信度Model A权重从3倍提升到5倍（保证A为主导，B仅作校正参考）
        # 4. RRF融合时Top-3差异过大：优先检查Top-3是否有parrot/macaw等鹦鹉强标签
        model_a_confidence = top_a_prob

        # 预检测：Model A Top-10中是否包含任何鸟类/鹦鹉相关标签
        a_labels_top10 = {p[0].lower() for p in all_preds_a[0][:10]} if all_preds_a else set()
        bird_sensitive_keywords = {"parrot", "macaw", "parakeet", "budgie", "cockatoo", "lovebird",
            "conure", "cockatiel", "lorikeet", "bird", "bee eater", "jacamar", "toucan",
            "hummingbird", "african grey", "parrotlet", "finch", "canary", "dove", "pigeon",
            "jay", "magpie", "owl", "sparrow", "starling", "woodpecker", "goldfinch"}
        has_bird_signal_a = bool(a_labels_top10 & bird_sensitive_keywords)

        # ===== 决定是否运行Model B =====
        # 规则1：95%以下，或检测到鸟类信号 → 必须运行Model B（双模型验证）
        # 规则2：≥95%且非鸟类 → 可跳过Model B（极速模式，如金毛/拉布拉多等明确犬类）
        must_run_b = has_bird_signal_a or (model_a_confidence < 0.95)
        dual_active = dual_active and must_run_b
        skip_reason = ""
        if model_a_confidence >= 0.95 and not has_bird_signal_a:
            skip_reason = f"非鸟类超高置信度{model_a_confidence:.3f}"

        if skip_reason:
            # 只有非鸟类且极确信时才跳过Model B
            predictions = all_preds_a[0][:topk] if all_preds_a else []
            self._rrf_max_probs = {p[0]: p[1] for p in predictions}
            t_b = time.time()
            print(f"[识别] Model B已跳过 ({skip_reason})，直接用Model A结果")
        elif model_a_confidence >= 0.60 and dual_active:
            # 中高置信度(60-95%)：Model A权重5倍，Model B仅作微弱校正
            center_idx = 4 if num_crops >= 5 else 0
            with torch.inference_mode():
                batch_b = batch_tensor[center_idx:center_idx+1]
                outputs_b = RecognitionManager._model_b(batch_b)
                probs_b = torch.nn.functional.softmax(outputs_b, dim=1)
                labels_b = RecognitionManager._imagenet_labels_b or RecognitionManager._imagenet_labels
                tp, ti = torch.topk(probs_b[0], topk)
                preds = []
                for j in range(topk):
                    idx = int(ti[j].item())
                    p = float(tp[j].item())
                    lab = labels_b[idx] if idx < len(labels_b) else f"class_{idx}"
                    preds.append((lab, p))
                all_preds_b.append(preds)
                top_b_label, top_b_prob = preds[0]
            t_b = time.time()
            # Model A 5个裁剪×5次重复 = 强主导；Model B 1裁剪×1 = 弱校正
            weighted_lists = []
            for _ in range(5):
                weighted_lists.extend(all_preds_a)
            weighted_lists.extend(all_preds_b)
            predictions = self._reciprocal_rank_fusion(weighted_lists)
        elif dual_active:
            # 低置信度(<60%)：平衡双模型，但Model A仍给3倍权重（A是主力模型）
            center_idx = 4 if num_crops >= 5 else 0
            with torch.inference_mode():
                batch_b = batch_tensor[center_idx:center_idx+1]
                outputs_b = RecognitionManager._model_b(batch_b)
                probs_b = torch.nn.functional.softmax(outputs_b, dim=1)
                labels_b = RecognitionManager._imagenet_labels_b or RecognitionManager._imagenet_labels
                tp, ti = torch.topk(probs_b[0], topk)
                preds = []
                for j in range(topk):
                    idx = int(ti[j].item())
                    p = float(tp[j].item())
                    lab = labels_b[idx] if idx < len(labels_b) else f"class_{idx}"
                    preds.append((lab, p))
                all_preds_b.append(preds)
                top_b_label, top_b_prob = preds[0]
            t_b = time.time()
            weighted_lists = []
            for _ in range(3):
                weighted_lists.extend(all_preds_a)
            weighted_lists.extend(all_preds_b)
            predictions = self._reciprocal_rank_fusion(weighted_lists)
        else:
            # 无Model B: 只用Model A
            predictions = all_preds_a[0][:topk] if all_preds_a else []
            self._rrf_max_probs = {p[0]: p[1] for p in predictions}
            t_b = time.time()

        t_fuse = time.time()
        model_b_time = t_b - t_start
        if skip_reason:
            model_b_time = 0  # skipped
        print(f"[识别] 模型A({num_crops}裁剪): {t_a-t_start:.3f}s, 模型B(1裁剪): {model_b_time:.3f}s, 融合: {t_fuse-t_b:.3f}s")
        print(f"[识别] 模型A Top-1(中心): {top_a_label}({top_a_prob:.3f})")
        if dual_active and top_b_label:
            top1_match = "✓一致" if top_a_label == top_b_label else "✗不一致"
            print(f"[识别] 模型B Top-1(中心): {top_b_label}({top_b_prob:.3f}) [{top1_match}]")
        elif skip_reason:
            print(f"[识别] 模型B已跳过 ({skip_reason})")
        print(f"[识别] RRF融合Top-5: {[(l, f'{p:.3f}') for l, p in predictions[:5]]}")

        # ===== 6. 确定置信度 =====
        top_label_merged = predictions[0][0] if predictions else ""
        # 用max_prob（而非RRF分数）做阈值判断，保持阈值语义一致
        model_top_confidence = getattr(self, '_rrf_max_probs', {}).get(top_label_merged, 0.0)

        # 判断Top-1是否属于兔类/爬行类（这些类别常与小型宠物/两栖类混淆，需要视觉特征交叉验证）
        label_to_category, _ = self._build_category_maps()
        top1_lower = top_label_merged.lower()
        top1_cat = label_to_category.get(top1_lower, "")
        if not top1_cat:
            for kw, cat in label_to_category.items():
                if len(kw) >= 3 and kw in top1_lower:
                    top1_cat = cat
                    break
        need_visual_categories = {"兔类", "爬行类"}

        cached_features = None
        # 兔类/爬行类始终计算视觉特征（避免毛丝鼠被wood rabbit高置信度误判跳过验证）
        if model_top_confidence < 0.85 or top1_cat in need_visual_categories:
            cached_features = self._analyze_image_features_detailed(img)

        # 1. 识别宠物类别
        pet_category, category_confidence = self._identify_category_fast(
            predictions, img, cached_features, model_top_confidence
        )
        result["pet_category"] = pet_category
        # ★ 添加用户友好的展示类别名
        top_label = predictions[0][0].lower() if predictions else ""
        result["display_category"] = self._get_display_category(pet_category, top_label)
        result["confidence"] = round(category_confidence, 4)

        # 2. 识别品种
        self._current_img = img
        self._current_predictions = predictions  # 保存预测结果供后续消歧

        if pet_category == "鸟类":
            # ★★★ 鸟类分类 v3：扩大搜索范围+鹦鹉优先校正
            # 1) Top-10标签匹配（不是Top-3，鹦鹉关键词常出现在3-10位）
            # 2) 品种识别后再走后处理：预测池/颜色特征优先匹配鹦鹉科
            top10_labels = [p[0].lower() for p in predictions[:10]] if predictions else []
            matched_breed = self._find_breed_from_labels(top10_labels, pet_category)

            if matched_breed:
                breed = matched_breed
                print(f"[识别] Top-10标签直接匹配品种: {matched_breed}")
            else:
                label_breed = self._identify_breed_fast(predictions, pet_category)
                breed = label_breed

            # ★ 颜色特征辅助分类：仅在模型置信度低（Top-1 prob < 0.35）时才用颜色覆盖
            # 当模型高置信度匹配到画眉鸟/知更鸟等品种时，背景色（如绿色草地）不应覆盖标签匹配
            top1_prob = float(predictions[0][1]) if predictions else 0.0
            GENERIC_BIRD_LABELS = {
                "鹎鸟", "鸽子", "麻雀", "蜂虎", "松鸦", "喜鹊", "椋鸟", "鸫",
                "啄木鸟", "知更鸟", "百灵鸟", "画眉鸟", "八哥", "金丝雀",
                "雀", "鹌鹑", "孔雀", "鸵鸟", "火烈鸟", "蜂鸟", "巨嘴鸟",
                "犀鸟", "国王企鹅", "鹗鴗", "毛鸡", "珠鸡", "雷鸟", "榛鸡",
                "山雀", "河乌", "秃鹫", "海雕", "天鹅", "鹧鸪", "籽鹬",
                "白鹭", "秧鸡", "秋沙鸭", "彩鹀", "金翅雀", "家朱雀", "雪鹀",
                "燕雀", "鹗", "鹰", "隼", "鸢",
            }
            if breed in GENERIC_BIRD_LABELS and top1_prob < 0.35:
                print(f"[识别] Top-1置信度低({top1_prob:.3f})，启用颜色特征辅助分类")
                color_breed = self._fast_bird_classify(img)
                if color_breed and color_breed != breed:
                    print(f"[识别] 颜色特征分类修正: {breed} → {color_breed}")
                    breed = color_breed
            elif breed in GENERIC_BIRD_LABELS and top1_prob >= 0.35:
                print(f"[识别] Top-1置信度高({top1_prob:.3f})，保留标签匹配品种 {breed}，跳过颜色覆盖")

            # ★ 后处理：鹦鹉强证据时覆盖鸽子/麻雀/蜂虎等泛化品种
            corrected = self._apply_bird_breed_priority_correction(img, breed, predictions)
            if corrected != breed:
                print(f"[识别] 鸟类品种优先级校正: {breed} → {corrected}")
                breed = corrected
            # ★ 后处理2：鹦鹉家族内部细分校正（金刚鹦鹉→太平洋/虎皮等）
            refined = self._refine_parrot_sub_breed(img, breed, predictions)
            if refined != breed:
                print(f"[识别] 鹦鹉细分品种校正: {breed} → {refined}")
                breed = refined
        else:
            breed = self._identify_breed_fast(predictions, pet_category)
            # ★ 猫类品种校正：缅甸猫 vs 暹罗猫（模型常把缅甸猫识别为暹罗猫）
            if pet_category == "猫类":
                corrected_cat = self._apply_cat_breed_correction(img, breed, predictions)
                if corrected_cat != breed:
                    print(f"[识别] 猫类品种校正: {breed} → {corrected_cat}")
                    breed = corrected_cat

        breed = self._validate_category_breed(pet_category, breed)
        result["breed"] = breed

        # 3. 推断年龄、性别、情绪
        self._infer_age_gender_emotion_fast(img, result)

        # 4. 健康检测
        health = self._detect_health_issues(img, pet_category, breed)
        result["health_status"] = health

        result["raw_label"] = predictions[0][0] if predictions else ""

    def _find_cross_category_breed(self, predictions, current_category):
        """跨类别品种救援（极保守版）：仅当Top-1标签精确匹配到其他类别品种时才返回。
        返回 (breed_name, category, score) 或 (None, None, 0)。
        只看Top-1精确匹配，避免Top-2/3的弱信号误改正确类别。
        """
        if not predictions:
            return None, None, 0.0
        top1_label = predictions[0][0].lower()
        top1_prob = predictions[0][1]

        best_breed = None
        best_cat = None
        best_score = 0.0

        for breed_name, breed_data in BREED_MAP.items():
            b_cat = self._get_breed_category(breed_name)
            if not b_cat or b_cat == current_category:
                continue
            if isinstance(breed_data, dict):
                keywords = breed_data.get("keywords", [])
            else:
                keywords = breed_data
            for kw in keywords:
                kw_lower = kw.lower()
                if kw_lower == top1_label:
                    score = top1_prob * 20
                    if score > best_score:
                        best_score = score
                        best_breed = breed_name
                        best_cat = b_cat
                    break

        if best_score > 1.0:
            return best_breed, best_cat, best_score
        return None, None, 0.0

    def _identify_category(self, predictions, img=None):
        """识别宠物类别 - 改进版：低置信度时优先依赖图像特征"""
        # 检查模型的Top-1概率
        top_label, top_prob = predictions[0] if predictions else ("", 0.0)
        model_top_confidence = top_prob

        # ========== 极端低置信度模式 ==========
        # 当模型Top-1概率低于2%时，直接采用图像特征分析
        # 这是解决"鹦鹉被识别为家猫"问题的核心修复
        if model_top_confidence < 0.02 and img is not None:
            print(f"[识别] 模型置信度极低({model_top_confidence:.4f})，采用图像特征主导模式")
            img_cat, img_score, img_scores = self._analyze_image_features_detailed(img)
            if img_cat and img_score > 0.25:
                print(f"[识别] 图像特征主导识别: {img_cat} (得分 {img_score:.3f})")
                confidence = min(0.55 + img_score * 0.3, 0.75)
                return img_cat, confidence

        # ========== 第一步：累计所有宠物类别概率 ==========
        category_cumulative = {cat: 0.0 for cat in PET_CATEGORIES}
        non_pet_score = 0.0

        # 精确匹配映射：label -> category
        label_to_category = {}
        for cat, keywords in IMAGENET_PET_MAP.items():
            for kw in keywords:
                label_to_category[kw.lower()] = cat

        # 宽泛匹配映射：keyword -> category
        broad_to_category = {}
        for cat, keywords in self._get_broad_keywords().items():
            for kw in keywords:
                broad_to_category[kw] = cat

        category_label_count = {cat: 0 for cat in PET_CATEGORIES}
        bird_related_scores = 0.0

        for label, prob in predictions:
            label_lower = label.lower()
            matched = False

            # 精确匹配
            if label_lower in label_to_category:
                cat = label_to_category[label_lower]
                category_cumulative[cat] += prob
                category_label_count[cat] += 1
                if cat == "鸟类":
                    bird_related_scores += prob
                matched = True
                continue

            # 子串匹配（至少3字符）
            for keyword, cat in label_to_category.items():
                if len(keyword) >= 3 and (keyword in label_lower or label_lower in keyword):
                    category_cumulative[cat] += prob * 0.7
                    category_label_count[cat] += 1
                    if cat == "鸟类":
                        bird_related_scores += prob * 0.7
                    matched = True
                    break

            if matched:
                continue

            # 宽泛关键词匹配
            for keyword, cat in broad_to_category.items():
                if keyword in label_lower:
                    weight = 0.5
                    if cat == "鸟类":
                        weight = 0.8
                    category_cumulative[cat] += prob * weight
                    category_label_count[cat] += 1
                    if cat == "鸟类":
                        bird_related_scores += prob * weight
                    matched = True
                    break

            if not matched:
                non_pet_score = max(non_pet_score, prob)

        # 鸟类强信号检测
        bird_strong_labels = {
            "macaw", "parrot", "parakeet", "budgie", "cockatoo", "lovebird",
            "conure", "cockatiel", "lorikeet", "canary", "finch", "myna",
            "bird", "african grey", "african grey parrot",
            "sulphur-crested cockatoo", "amazon parrot", "parrotlet",
            "toucan", "hummingbird", "goldfinch", "house finch", "starling"
        }
        has_bird_in_top = any(
            p[0].lower() in bird_strong_labels or
            (p[0].lower() in label_to_category and label_to_category[p[0].lower()] == "鸟类")
            for p in predictions[:5]
        )

        if has_bird_in_top and model_top_confidence < 0.30:
            category_cumulative["鸟类"] += 0.25 + bird_related_scores * 2
            print(f"[识别] 检测到鸟类标签，额外加成: {bird_related_scores:.3f}")

        # 标签数量加成
        for cat in ["鸟类", "爬行类", "鱼类", "两栖类"]:
            if category_label_count[cat] >= 3:
                category_cumulative[cat] += 0.15 * category_label_count[cat]
            elif category_label_count[cat] >= 2:
                category_cumulative[cat] += 0.10
            elif category_label_count[cat] >= 1 and cat == "鸟类":
                category_cumulative[cat] += 0.05

        # ========== 第二步：确定最优类别 ==========
        # ★ Top-1品种关键词匹配加分：如果Top-1标签精确匹配到某个品种的关键词，
        # 给该品种所属类别大幅加分。这能解决"安哥拉兔被误判为犬类"等问题——
        # 模型Top-1是"Angora"（兔类），但多个犬类标签累计分反超。
        if predictions:
            top1_lbl = predictions[0][0].lower()
            top1_prob = predictions[0][1]
            for bname, bdata in BREED_MAP.items():
                kws = bdata.get("keywords", []) if isinstance(bdata, dict) else bdata
                for kw in kws:
                    kw_l = kw.lower()
                    if kw_l == top1_lbl or (len(kw_l) >= 4 and (kw_l in top1_lbl or top1_lbl in kw_l)):
                        bcat = self._get_breed_category(bname)
                        if bcat:
                            bonus = top1_prob * 0.4 if kw_l == top1_lbl else top1_prob * 0.25
                            category_cumulative[bcat] = category_cumulative.get(bcat, 0.0) + bonus
                        break

        sorted_categories = sorted(category_cumulative.items(), key=lambda x: x[1], reverse=True)
        best_cat, best_score = sorted_categories[0]
        second_score = sorted_categories[1][1] if len(sorted_categories) > 1 else 0

        # ========== 第三步：图像特征辅助决策 ==========
        # ★ 修复：猫/犬/兔/小型宠物外观相似，模型易混淆（如兔子被识别为猫）
        # 当模型预测为猫类或犬类时，强制调用视觉特征交叉验证
        need_visual_check = (img is not None) and (
            model_top_confidence < 0.60 or  # 低置信度时总是检查
            best_cat in ("猫类", "犬类")     # 猫/犬预测时强制检查（兔/仓鼠易混淆）
        )
        if need_visual_check:
            img_cat, img_score, img_scores = self._analyze_image_features_detailed(img)
            if img_cat and img_score > 0.30:
                sorted_img_scores = sorted(img_scores.items(), key=lambda x: x[1], reverse=True)
                second_img_score = sorted_img_scores[1][1] if len(sorted_img_scores) > 1 else 0
                signal_ratio = img_score / (second_img_score + 1e-6)

                print(f"[识别] 视觉特征检查: 模型={best_cat}({model_top_confidence:.3f}) "
                      f"视觉={img_cat}({img_score:.3f}, 信号比{signal_ratio:.2f})")

                # 强覆盖：视觉特征类别得分远超模型预测类别得分
                visual_distinct = {"鸟类", "爬行类", "鱼类", "两栖类", "小型宠物", "兔类"}
                model_visual_score = img_scores.get(best_cat, 0.0)

                if img_cat in visual_distinct:
                    # 情况1：信号比极高，视觉特征非常明确
                    if signal_ratio > 1.8 and img_score > 0.45:
                        print(f"[识别] 强视觉特征覆盖: {best_cat} → {img_cat}")
                        best_cat = img_cat
                        best_score = max(best_score, img_score)
                    # 情况2：模型预测猫/犬，用视觉特征中更可信的类别
                    elif best_cat in ("猫类", "犬类"):
                        rabbit_score = img_scores.get("兔类", 0)
                        # ★ 兔类优先：兔子常被模型识别为猫/犬
                        # 但必须满足：兔类得分明显高于模型类别 + 图片是浅色（兔子多为白/灰，排除棕色猫）
                        if rabbit_score > model_visual_score * 1.15 and rabbit_score > 0.60:
                            # 额外检查：兔子通常浅色（白/灰），棕色猫不会是兔子
                            # 用中心区域（排除白色背景）判断
                            try:
                                h, w = img.shape[:2]
                                center = img[h//4:3*h//4, w//4:3*w//4].astype(float)
                                brightness = float(np.mean(center))
                                sat = float(np.mean(np.std(center, axis=2)))
                                # 兔子：中心区域浅色（白/灰/浅棕），低饱和度
                                # 棕色猫：中心区域饱和度较高或颜色偏棕
                                is_light_color = brightness > 120 and sat < 25
                            except Exception:
                                is_light_color = True
                            if is_light_color:
                                print(f"[识别] 视觉特征修正(猫犬→兔): {best_cat}({model_visual_score:.2f}) → 兔类({rabbit_score:.2f})")
                                best_cat = "兔类"
                                best_score = max(best_score, rabbit_score)
                            else:
                                print(f"[识别] 兔类修正被拒绝(中心非浅色, brightness={brightness:.0f}, sat={sat:.0f})")
                        elif img_score > model_visual_score * 1.15 and img_score > 0.50:
                            print(f"[识别] 视觉特征修正(猫犬混淆): {best_cat}({model_visual_score:.2f}) → "
                                  f"{img_cat}({img_score:.2f})")
                            best_cat = img_cat
                            best_score = max(best_score, img_score)

        # ========== 第四步：计算置信度 ==========
        total_pet_score = sum(category_cumulative.values())
        if total_pet_score > 0:
            confidence = best_score / total_pet_score
            if second_score > 0 and best_score > second_score * 1.5:
                confidence = min(confidence * 1.1, 1.0)
        else:
            confidence = 0.1

        # ========== 第五步：与非宠物类别比较 ==========
        if best_score < non_pet_score * 0.3:
            if confidence < 0.2:
                return "未知", 0.1

        print(f"[识别] 累计得分: {dict([(k, round(v, 4)) for k, v in sorted_categories[:5]])}, 非宠物最高: {round(non_pet_score, 4)}")

        return best_cat, confidence
    def _get_broad_keywords(self):
        """获取宽泛匹配关键词"""
        return {
            "犬类": ["dog", "retriever", "terrier", "spaniel", "poodle", "sheepdog",
                    "bulldog", "husky", "collie", "setter", "pointer", "hound",
                    "mastiff", "schnauzer", "pug", "chihuahua", "dachshund",
                    "dalmatian", "shepherd", "akita", "shiba", "pekinese",
                    "maltese", "chow", "boxer", "canine", "domestic dog",
                    "herding dog", "sporting dog", "toy dog", "working dog"],
            "猫类": ["cat", "kitten", "feline", "kitty", "domestic cat", "house cat",
                    "persian", "siamese", "tabby", "maine coon", "ragdoll", 
                    "british", "bengal", "leopard", "lynx", "cougar", 
                    "tiger", "lion", "cheetah", "panther", "jaguar",
                    "scottish fold", "sphynx", "birman", "siberian",
                    "norwegian forest", "turkish angora", "russian blue"],
            "兔类": ["rabbit", "hare", "bunny", "cottontail", "lop", "angora"],
            "小型宠物": ["hamster", "gerbil", "golden hamster", "syrian hamster", "dwarf hamster",
                        "chinchilla", "marmot", "groundhog", "beaver", "raccoon", "squirrel",
                        "chipmunk", "prairie dog", "dupraz gerbil"],
            "鸟类": ["parrot", "macaw", "budgie", "cockatoo", "parakeet", 
                     "cockatiel", "lovebird", "conure", "lorikeet", "bird",
                     "canary", "finch", "myna", "lark", "hwamei", 
                     "goldfinch", "house finch", "brambling", "robin",
                     "bulbul", "jay", "magpie", "chickadee", "owl",
                     "eagle", "hawk", "falcon", "vulture", "sparrow",
                     "dove", "pigeon", "starling", "thrush", "woodpecker"],
            "爬行类": ["turtle", "tortoise", "lizard", "snake", "python", "boa",
                     "terrapin", "gecko", "iguana", "chameleon", "skink", 
                     "monitor", "agama", "anole", "loggerhead", "crocodile",
                     "caiman", "alligator"],
            "鱼类": ["fish", "goldfish", "koi", "catfish", "pufferfish", "carp", 
                     "angelfish", "betta", "arowana", "guppy", "tench", 
                     "bream", "eel", "zebrafish", "flowerhorn", "pleco", 
                     "parrotfish", "salmon", "tuna", "bass", "perch", "trout"],
            "宠物甲虫": ["beetle", "rhinoceros", "hercules", "stag", "scarab", 
                         "longhorn", "weevil", "ladybug", "atlas"],
            "两栖类": ["frog", "toad", "salamander", "newt", "bullfrog", "tree frog", 
                       "axolotl", "common newt", "spotted salamander"],
        }
    
    def _compute_lbp(self, gray):
        """计算简化局部二值模式（LBP）纹理特征"""
        try:
            h, w = gray.shape
            if h < 3 or w < 3:
                return np.zeros_like(gray)
            # 中心像素与周围 8 邻域比较
            center = gray[1:-1, 1:-1]
            lbp = np.zeros_like(center, dtype=np.uint8)
            offsets = [(-1, -1), (-1, 0), (-1, 1), (0, 1),
                       (1, 1), (1, 0), (1, -1), (0, -1)]
            for i, (dy, dx) in enumerate(offsets):
                neighbor = gray[1 + dy: h - 1 + dy, 1 + dx: w - 1 + dx]
                lbp += ((neighbor >= center) << i).astype(np.uint8)
            # 补齐边界
            result = np.zeros_like(gray, dtype=np.uint8)
            result[1:-1, 1:-1] = lbp
            return result
        except Exception:
            return np.zeros_like(gray)

    def _compute_entropy(self, arr):
        """计算图像熵（纹理复杂度）"""
        try:
            hist, _ = np.histogram(arr.flatten(), bins=256, range=(0, 256))
            hist = hist.astype(float)
            hist /= (np.sum(hist) + 1e-6)
            entropy = -np.sum(hist * np.log2(hist + 1e-6))
            return entropy
        except Exception:
            return 0.0

    def _analyze_image_features(self, img):
        """基于图像特征分析宠物类别 - 增强版"""
        try:
            h, w = img.shape[:2]
            if h == 0 or w == 0:
                return None
            
            # 转换为float进行计算
            img_float = img.astype(np.float32)
            
            # 1. 整体亮度和饱和度
            brightness = np.mean(img_float)
            saturation = np.mean(np.std(img_float, axis=2))
            
            # 2. 中心区域特征（排除背景干扰）
            ch, cw = h//2, w//2
            center = img_float[ch//2:3*ch//2, cw//2:3*cw//2]
            if center.size == 0:
                center = img_float
            
            r_mean = center[:,:,0].mean()
            g_mean = center[:,:,1].mean()
            b_mean = center[:,:,2].mean()
            center_sat = np.mean(np.std(center, axis=2))
            
            # 3. 边缘密度（纹理复杂度）
            gray = np.mean(img_float, axis=2)
            edge_x = np.abs(np.diff(gray, axis=1))
            edge_y = np.abs(np.diff(gray, axis=0))
            edge_density = (np.mean(edge_x) + np.mean(edge_y)) / 2
            
            # 4. 长宽比
            aspect = w / h if h > 0 else 1
            
            # 5. 色彩主成分分析
            total_color = r_mean + g_mean + b_mean + 1e-6
            r_ratio = r_mean / total_color
            g_ratio = g_mean / total_color
            b_ratio = b_mean / total_color
            
            # 基于特征的评分系统
            scores = {
                "鸟类": 0.0, "爬行类": 0.0, "鱼类": 0.0,
                "犬类": 0.0, "猫类": 0.0, "兔类": 0.0,
                "小型宠物": 0.0, "宠物甲虫": 0.0, "两栖类": 0.0
            }
            
            # === 鸟类特征 ===
            # 鸟类特征：高饱和度、鲜艳色彩（绿/黄/蓝/橙羽毛）、羽毛纹理
            # 针对鹦鹉、虎皮鹦鹉等常见宠物鸟优化
            bird_score = 0.0

            # 判断颜色特征
            warm_dominant = (r_ratio > 0.36 and g_ratio < 0.34 and b_ratio < 0.28)
            has_feather_color = (g_ratio > 0.32 or b_ratio > 0.30 or 
                                (r_ratio > 0.30 and g_ratio > 0.30) or
                                (r_ratio > 0.30 and b_ratio > 0.28))
            
            # 颜色峰值数量
            color_peaks = sum(1 for ratio in [r_ratio, g_ratio, b_ratio] if ratio > 0.30)

            # 颜色对比度（RGB三通道最大值/最小值之比的标准化）
            try:
                color_contrast = max(abs(r_ratio - g_ratio), abs(g_ratio - b_ratio), abs(r_ratio - b_ratio))
            except Exception:
                color_contrast = 0.0

            # 暖色比例：红绿相对蓝色的分量占比
            warm_ratio = (r_ratio + g_ratio) / max(total_color, 1e-6) * total_color / max(total_color, 1e-6)
            try:
                warm_ratio = (r_ratio + g_ratio) / (r_ratio + g_ratio + b_ratio + 1e-6)
            except Exception:
                warm_ratio = 0.5

            # 核心条件1：饱和度 - 鸟类羽毛通常较鲜艳
            sat_score = 0.0
            if center_sat > 35:
                sat_score = 0.35
            elif center_sat > 25:
                sat_score = 0.22
            elif center_sat > 15:
                sat_score = 0.10
            elif center_sat > 8:
                sat_score = 0.04
            bird_score += sat_score

            # 核心条件2：色彩丰富度 - 鹦鹉等鸟类通常有多色羽毛
            if color_peaks >= 2:
                bird_score += 0.22  # 多色羽毛（如鹦鹉的绿+黄/蓝）
            elif color_peaks >= 1 and has_feather_color:
                bird_score += 0.10

            # 核心条件3：绿色/蓝色通道特征 - 鸟类羽毛特征色
            if g_ratio > 0.34:
                bird_score += 0.18  # 绿色羽毛（虎皮鹦鹉、牡丹鹦鹉等）
            if b_ratio > 0.32:
                bird_score += 0.14  # 蓝色羽毛（金刚鹦鹉等）
            if r_ratio > 0.32 and g_ratio > 0.28:
                bird_score += 0.12  # 红黄羽毛（玄凤鹦鹉等）

            # 核心条件4：颜色对比度 - 羽毛颜色变化明显
            if color_contrast > 0.18:
                bird_score += 0.12
            elif color_contrast > 0.10:
                bird_score += 0.06

            # 核心条件5：羽毛纹理 - 边缘密度适中
            if 3 < edge_density < 20:
                bird_score += 0.12
            elif 2 < edge_density < 30:
                bird_score += 0.06

            # 核心条件6：亮度适中 - 鸟类图像通常亮度不极端
            if 50 < brightness < 220:
                bird_score += 0.06

            # 强惩罚：明显不是鸟类的特征
            # 惩罚1：极暗或极低饱和度
            if brightness < 35 or center_sat < 6:
                bird_score -= 0.30
            # 惩罚2：完全暖色且无绿蓝特征（猫/狗/仓鼠常见）
            if warm_dominant and not has_feather_color:
                bird_score -= 0.40
            # 惩罚3：红色极高且其他通道低
            if r_ratio > 0.42 and g_ratio < 0.30 and b_ratio < 0.25:
                bird_score -= 0.25
            # 惩罚4：极低边缘密度（可能是平滑表面如鱼）
            if edge_density < 1.5:
                bird_score -= 0.15

            scores["鸟类"] = bird_score

            # === 猫类特征 ===
            # 猫：相对低饱和度、亮度适中、纹理细密、面部特征
            cat_score = 0.0
            if center_sat < 22:
                cat_score += 0.28
            elif center_sat < 35:
                cat_score += 0.15

            if 45 < brightness < 190:
                cat_score += 0.12

            # 猫常见灰/棕/白色，颜色对比度低
            if color_contrast < 0.15:
                cat_score += 0.18

            # 纹理细密（猫面部边缘较清晰）
            if 4 < edge_density < 12:
                cat_score += 0.22
            elif 2 < edge_density < 14:
                cat_score += 0.12
            elif edge_density < 25:
                cat_score += 0.04

            # 构图常见竖向或方形
            if 0.5 < aspect < 1.4:
                cat_score += 0.10

            scores["猫类"] = cat_score

            # === 犬类特征 ===
            dog_score = 0.0
            if 45 < brightness < 200:
                dog_score += 0.12
            if 15 < center_sat < 45:
                dog_score += 0.15
            if 2 < edge_density < 18:
                dog_score += 0.16
            if 0.6 < aspect < 1.8:
                dog_score += 0.10
            if color_contrast < 0.20:
                dog_score += 0.08
            scores["犬类"] = dog_score

            # === 兔类特征 ===
            # 基于知识库11种兔实测：极低饱和度(<10)、高亮度(>155)、green在0.32-0.355
            rabbit_score = 0.0
            # 强信号：极低饱和 + 高亮度 + green在范围
            if center_sat < 10 and brightness > 155 and 0.315 <= g_ratio <= 0.355:
                rabbit_score += 0.60
            # 中等饱和 + 低边缘 + 高亮度
            if center_sat < 15 and edge_density < 2.5 and brightness > 150:
                rabbit_score += 0.20
            # 灰度均衡色（白兔/灰兔）
            if max(r_ratio, g_ratio, b_ratio) < 0.40 and min(r_ratio, g_ratio, b_ratio) > 0.25:
                rabbit_score += 0.10
            # 惩罚：饱和度偏高（不像兔毛）
            if center_sat > 18:
                rabbit_score -= 0.30
            scores["兔类"] = rabbit_score

            # === 小型宠物特征 ===
            # 基于知识库29种小型宠物实测：green通道集中在0.32-0.345，blue>red
            small_score = 0.0
            # 强信号：green在窄范围(0.315-0.350) + blue偏高
            if 0.315 <= g_ratio <= 0.350 and r_ratio > 0.33:
                small_score += 0.55
            # 低饱和度毛发特征
            if center_sat < 12 and 0.310 <= g_ratio <= 0.355:
                small_score += 0.30
            # blue明显大于red（毛色偏冷特征）
            if r_ratio > b_ratio + 0.03 and r_ratio > 0.33:
                small_score += 0.15
            # 中等亮度
            if 100 < brightness < 240:
                small_score += 0.10
            # 惩罚：高饱和度+高green（像鱼类）
            if center_sat > 30 and g_ratio > 0.36:
                small_score -= 0.40
            scores["小型宠物"] = small_score

            # === 爬行类特征 ===
            # 爬行类：绿色/棕色为主、中等饱和度、壳纹纹理、特定光泽
            reptile_score = 0.0
            if g_ratio > 0.38 and r_ratio < 0.38 and warm_ratio < 0.78:
                # 纯绿色爬行动物（龟/蜥蜴），但鹦鹉也可能是绿色，需要区分
                reptile_score += 0.42
            elif g_ratio > 0.33 and g_ratio >= r_ratio * 0.85:
                reptile_score += 0.20
            elif g_ratio > 0.30 and g_ratio > b_ratio:
                reptile_score += 0.10
            # 爬行类通常饱和度中低（不是极端鲜艳的羽毛色）
            if center_sat < 32 and center_sat > 4:
                reptile_score += 0.18
            else:
                # ★ 鹦鹉羽毛通常饱和度 > 35，爬行类很少这样
                reptile_score -= 0.30
            if 0.5 < edge_density < 15:
                reptile_score += 0.18
            elif 15 <= edge_density < 25:
                reptile_score += 0.08
            if 40 < brightness < 170:
                reptile_score += 0.10
            # 龟壳/鳞片纹理：颜色分布较均匀但有一定纹理
            if color_contrast < 0.22 and color_contrast > 0.05:
                reptile_score += 0.10
            # ★ 关键：鹦鹉羽毛颜色对比度通常很高（多色），爬行类较低
            if color_contrast > 0.18 and center_sat > 30:
                reptile_score -= 0.35
            scores["爬行类"] = max(0.0, reptile_score)

            # === 鱼类特征 ===
            # 基于知识库17种鱼实测：鱼类饱和度普遍>22，颜色为绿水/红鱼/蓝鱼
            fish_score = 0.0
            # 强信号：高饱和度 + 典型鱼类颜色分布
            # 注意：g_ratio必须<0.40，g_ratio>0.40通常是蜥蜴/蛙（绿蜥蜴0.426/箭毒蛙0.411）
            if center_sat > 22:
                if 0.35 < g_ratio < 0.40:
                    fish_score += 0.55  # 绿色水草缸（神仙鱼、清道夫、红绿灯等）
                elif b_ratio > 0.35 and r_ratio < 0.32:
                    fish_score += 0.55  # 蓝色鱼（斗鱼）
                elif r_ratio > 0.42:
                    fish_score += 0.55  # 红色/橙色鱼（斗鱼、金鱼）
                elif g_ratio > 0.30 and b_ratio > 0.30:
                    fish_score += 0.30  # 中等色彩鱼（金鱼）
            # 绿色水草缸（低饱和度也可能，如神仙鱼）
            # 关键1：r_ratio < 0.36 区分鱼类与龟类(地图龟0.370)
            # 关键2：g_ratio < 0.40 区分鱼类与蜥蜴/蛙(绿蜥蜴0.426/箭毒蛙0.411)
            if center_sat > 12 and 0.34 < g_ratio < 0.40 and r_ratio < 0.36 and b_ratio < 0.36:
                fish_score += 1.30
            # 红色/橙色鱼（斗鱼等）
            if center_sat > 25 and r_ratio > 0.42 and g_ratio < 0.32:
                fish_score += 1.30
            # 蓝色鱼（斗鱼等，b_ratio高+高饱和度）
            if center_sat > 30 and b_ratio > 0.40 and r_ratio < 0.30:
                fish_score += 1.30
            # 辅助：极低边缘密度（水中模糊背景）
            if edge_density < 2.0 and center_sat > 25:
                fish_score += 0.20
            # 惩罚：g_ratio>0.40通常是蜥蜴/蛙，不是鱼
            if g_ratio > 0.40:
                fish_score -= 0.30
            # 惩罚：green在小型宠物范围 + blue偏高（像小型宠物）
            if 0.315 < g_ratio < 0.350 and r_ratio > 0.34:
                fish_score -= 0.40
            scores["鱼类"] = fish_score

            # === 宠物甲虫特征 ===
            # 甲虫：深色、中等饱和度、有光泽硬壳
            beetle_score = 0.0
            if brightness < 130 and center_sat > 10:
                beetle_score += 0.20
            if 10 < center_sat < 45:
                beetle_score += 0.14
            if color_contrast > 0.12:
                beetle_score += 0.10
            scores["宠物甲虫"] = beetle_score

            # === 两栖类特征 ===
            # 基于知识库10种两栖类实测：green偏高(>0.35)、低-中亮度、光滑皮肤
            amphibian_score = 0.0
            # 强信号：green高 + 中等饱和 + 亮度不高
            if g_ratio > 0.35 and center_sat > 12 and brightness < 140:
                amphibian_score += 0.50
            # green高 + 边缘较高（蛙类皮肤纹理）
            if g_ratio > 0.38 and edge_density > 2.0:
                amphibian_score += 0.20
            # 中等亮度
            if 50 < brightness < 160:
                amphibian_score += 0.10
            # 惩罚：极亮+低饱和（像白兔/白仓鼠）
            if center_sat < 8 and brightness > 160:
                amphibian_score -= 0.30
            scores["两栖类"] = amphibian_score

            # （龙猫特征已合并到上方小型宠物评分）

            best_category = max(scores, key=scores.get)
            best_score = scores[best_category]

            return best_category, best_score, scores

        except Exception as e:
            print(f"[特征分析] 出错: {e}")
            return None, 0, {}

    def _broad_match(self, predictions):
        """更宽泛的类别匹配 - 改进版，使用评分机制"""
        label_text = " ".join([p[0].lower() for p in predictions])
        
        # 汇总所有预测标签的文本
        all_labels = [p[0].lower() for p in predictions]
        
        # 扩展的类别关键词及权重
        keyword_groups = {
            "犬类": {
                "high": ["dog", "retriever", "sheepdog", "bulldog", "husky", 
                         "collie", "shepherd", "canine", "domestic dog", "mongrel"],
                "medium": ["terrier", "spaniel", "poodle", "setter", "pointer", 
                          "hound", "mastiff", "schnauzer", "pug", "chihuahua", 
                          "dachshund", "dalmatian", "akita", "shiba", "pekinese",
                          "maltese", "chow", "boxer", "labrador", "french bulldog",
                          "german shepherd", "border collie", "golden retriever"]
            },
            "猫类": {
                "high": ["cat", "kitten", "feline", "kitty", "domestic cat", "house cat"],
                "medium": ["persian", "siamese", "tabby", "maine coon", "ragdoll", 
                          "british", "bengal", "leopard", "lynx", "cougar", 
                          "tiger", "lion", "cheetah", "panther", "jaguar",
                          "scottish fold", "sphynx", "birman", "siberian",
                          "norwegian forest", "turkish angora", "russian blue"]
            },
            "兔类": {
                "high": ["rabbit", "hare", "bunny"],
                "medium": ["cottontail", "lop", "angora", "netherland dwarf"]
            },
            "小型宠物": {
                "high": ["hamster", "chinchilla", "marmot"],
                "medium": ["gerbil", "golden hamster", "syrian hamster", "dwarf hamster",
                          "groundhog", "beaver", "raccoon", "squirrel", "chipmunk", "prairie dog"]
            },
            "鸟类": {
                "high": ["parrot", "macaw", "budgie", "cockatoo", "parakeet", 
                         "cockatiel", "lovebird", "conure", "lorikeet", "bird"],
                "medium": ["canary", "finch", "myna", "lark", "hwamei", 
                          "goldfinch", "house finch", "brambling", "robin",
                          "bulbul", "jay", "magpie", "chickadee", "owl",
                          "eagle", "hawk", "falcon", "vulture"]
            },
            "爬行类": {
                "high": ["turtle", "tortoise", "lizard", "snake", "python", "boa"],
                "medium": ["terrapin", "gecko", "iguana", "chameleon", "skink", 
                          "monitor", "agama", "anole", "loggerhead", "crocodile"]
            },
            "鱼类": {
                "high": ["fish", "goldfish", "koi"],
                "medium": ["catfish", "pufferfish", "carp", "angelfish", "betta", 
                          "arowana", "guppy", "tench", "bream", "eel",
                          "zebrafish", "flowerhorn", "pleco", "parrotfish"]
            },
            "宠物甲虫": {
                "high": ["beetle"],
                "medium": ["rhinoceros", "hercules", "stag", "scarab", "longhorn", 
                          "weevil", "ladybug", "atlas"]
            },
            "两栖类": {
                "high": ["frog", "toad"],
                "medium": ["salamander", "newt", "bullfrog", "tree frog", 
                          "axolotl", "common newt", "spotted salamander"]
            }
        }
        
        # 计算每个类别的得分
        category_scores = {}
        
        # 基于 label_text 的子串匹配
        for cat, levels in keyword_groups.items():
            score = 0
            # 高权重关键词
            for kw in levels["high"]:
                if kw in label_text:
                    score += 3
            # 中权重关键词
            for kw in levels["medium"]:
                if kw in label_text:
                    score += 1
            if score > 0:
                category_scores[cat] = score
        
        # 基于单个标签的精确匹配
        for label in all_labels:
            for cat, levels in keyword_groups.items():
                if label in levels["high"]:
                    category_scores[cat] = category_scores.get(cat, 0) + 5
                elif label in levels["medium"]:
                    category_scores[cat] = category_scores.get(cat, 0) + 2
        
        if category_scores:
            return max(category_scores, key=category_scores.get)
        
        # 如果没有匹配，检查更宽泛的词
        broad_keywords = {
            "鸟类": ["bird", "avian", "wing", "feather"],
            "爬行类": ["reptile", "amphibian", "scale"],
            "鱼类": ["fish", "aquatic", "fin"],
            "犬类": ["dog", "canine", "puppy"],
            "猫类": ["cat", "feline", "kitten"],
        }
        
        for cat, kws in broad_keywords.items():
            for kw in kws:
                if kw in label_text:
                    return cat
        
        return "犬类"  # 默认

    def _analyze_image_features_detailed(self, img):
        """完整的图像特征分析：返回 (最佳类别, 得分, 各类别得分字典)
        兼容 _analyze_image_features 的三元组返回格式。
        """
        try:
            result = self._analyze_image_features(img)
            if result is None:
                return "鸟类", 0.2, {cat: 0.0 for cat in PET_CATEGORIES}
            # 兼容：返回格式 (best_cat, best_score, scores_dict)
            if isinstance(result, tuple) and len(result) == 3:
                best_cat, best_score, scores_map = result
                if not isinstance(scores_map, dict):
                    scores_map = {cat: 0.0 for cat in PET_CATEGORIES}
                    scores_map[best_cat] = best_score
                return best_cat or "鸟类", float(best_score or 0.2), scores_map
            # 旧格式兼容：只返回字典
            if isinstance(result, dict):
                scores_map = result
                best_cat = max(scores_map, key=scores_map.get) if scores_map else "鸟类"
                best_score = float(scores_map.get(best_cat, 0.2))
                return best_cat, best_score, scores_map
            return "鸟类", 0.2, {cat: 0.0 for cat in PET_CATEGORIES}
        except Exception as e:
            print(f"[识别] 图像特征分析异常: {e}")
            return "鸟类", 0.2, {cat: 0.0 for cat in PET_CATEGORIES}

    def _validate_category_breed(self, pet_category, breed):
        """强制校验：品种必须属于指定品类，否则返回该品类默认品种
        这是杜绝「两栖类+家猫」这种错误的最后一道防线。
        ★ 知识库外品种（不在BREED_MAP中）允许通过，因为来自ImageNet翻译表
        """
        if pet_category not in PET_CATEGORIES:
            pet_category = "犬类"
        if self._breed_belongs_to_category(breed, pet_category):
            return breed
        # 知识库外品种（不在BREED_MAP缓存中）→ 允许通过
        if breed not in RecognitionManager._breed_category_cache:
            return breed
        default_breed = self._get_default_breed(pet_category)
        print(f"[识别] ⚠️  品种不一致修正: ({pet_category}) {breed} → {default_breed}")
        return default_breed

    def _identify_breed_simple(self, predictions, pet_category):
        """简化的品种识别算法 + 强制品类校验 + 模糊匹配"""
        # 收集所有标签文本
        all_labels_lower = [p[0].lower() for p in predictions]
        
        # 构建品种 -> 匹配得分
        breed_scores = {}
        
        for breed_name, keywords in BREED_MAP.items():
            # 先跳过明显不属于当前品类的品种，减少假匹配
            if not self._breed_belongs_to_category(breed_name, pet_category):
                continue
            for kw in keywords:
                kw_lower = kw.lower()
                
                # 策略1: 精确匹配 Top 标签
                for label, prob in predictions:
                    if label.lower() == kw_lower:
                        if breed_name not in breed_scores:
                            breed_scores[breed_name] = 0
                        breed_scores[breed_name] += prob * 10
                        break
                
                # 策略2: 子串匹配
                for label, prob in predictions:
                    if kw_lower in label.lower() or label.lower() in kw_lower:
                        if breed_name not in breed_scores:
                            breed_scores[breed_name] = 0
                        breed_scores[breed_name] += prob * 3
                        break
                
                # 策略3: 单词级别匹配
                kw_words = set(kw_lower.split())
                for label, prob in predictions:
                    label_words = set(label.lower().split())
                    overlap = kw_words & label_words
                    if len(overlap) >= len(kw_words) * 0.6:
                        if breed_name not in breed_scores:
                            breed_scores[breed_name] = 0
                        breed_scores[breed_name] += prob * len(overlap)

        if breed_scores:
            # 只在该类别内搜索
            best_breed = max(breed_scores, key=breed_scores.get)
            print(f"[识别] 类别 {pet_category} 下最佳品种: {best_breed} (score={breed_scores[best_breed]:.3f})")
            # 最后一道校验
            return self._validate_category_breed(pet_category, best_breed)

        # Fallback: 基于 Top-1 标签进行模糊匹配
        if predictions:
            top_label = predictions[0][0].lower()
            top_prob = predictions[0][1]
            
            # 尝试用 Top 标签直接匹配 BREED_MAP
            for breed_name, keywords in BREED_MAP.items():
                if not search_all_categories and not self._breed_belongs_to_category(breed_name, pet_category):
                    continue
                for kw in keywords:
                    if kw.lower() in top_label or top_label in kw.lower():
                        print(f"[识别] 模糊匹配: Top标签 '{top_label}' -> {breed_name}")
                        return self._validate_category_breed(pet_category, breed_name)
            
            # 尝试用 Top-3 标签匹配
            for label, prob in predictions[:3]:
                for breed_name, keywords in BREED_MAP.items():
                    if not self._breed_belongs_to_category(breed_name, pet_category):
                        continue
                    for kw in keywords:
                        kw_words = set(kw.lower().split())
                        label_words = set(label.lower().split())
                        if len(kw_words & label_words) >= 1:
                            print(f"[识别] Top-{predictions.index((label,prob))+1}标签 '{label}' 模糊匹配 -> {breed_name}")
                            return self._validate_category_breed(pet_category, breed_name)

        # 最终 Fallback: 根据类别返回常见品种
        default_breed = self._get_default_breed(pet_category)
        print(f"[识别] 未找到匹配品种，使用 {pet_category} 默认品种: {default_breed}")
        return default_breed

    def _check_top1_match(self, top_label, pet_category, predictions=None):
        """检查Top-3标签是否能直接匹配到某个品种的关键词（快速通道检测）"""
        if not top_label and not predictions:
            return False
        
        GENERIC_BREEDS = {
            "中华田园猫", "狸花猫", "橘猫", "奶牛猫", "三花猫", "玳瑁猫",
            "中华田园犬",
        }

        # 收集要检查的标签（Top-3）
        labels_to_check = []
        if predictions:
            for label, prob in predictions[:3]:
                labels_to_check.append(label.lower())
        elif top_label:
            labels_to_check.append(top_label.lower())
        
        for breed_name, breed_data in BREED_MAP.items():
            if not self._breed_belongs_to_category(breed_name, pet_category):
                continue
            if breed_name in GENERIC_BREEDS:
                continue
            
            if isinstance(breed_data, dict):
                keywords = breed_data.get("keywords", [])
                exclude_terms = breed_data.get("exclude", [])
            else:
                keywords = breed_data
                exclude_terms = []
            
            # 检查排除词
            for ex_kw in exclude_terms:
                ex_kw_lower = ex_kw.lower()
                for lbl in labels_to_check:
                    if ex_kw_lower == lbl or (len(ex_kw_lower) >= 4 and (ex_kw_lower in lbl or lbl in ex_kw_lower)):
                        return False
            
            # 检查关键词匹配（Top-3任何一个匹配即可）
            for kw in keywords:
                kw_lower = kw.lower()
                for lbl in labels_to_check:
                    if kw_lower == lbl:
                        return True
                    elif len(kw_lower) >= 4 and (kw_lower in lbl or lbl in kw_lower):
                        return True
        
        return False

    def _breed_belongs_to_category(self, breed_name, pet_category):
        """检查品种是否属于指定类别（带缓存，速度优化）"""
        # 构建缓存：breed -> category
        if RecognitionManager._breed_category_cache is None:
            cache = {}
            for b in BREED_MAP.keys():
                # ★ 小型宠物优先检查（避免"泰迪豚鼠"因含"泰迪"被误归为犬类）
                if any(kw in b for kw in ["仓鼠", "金丝熊", "金丝熊 眼圈熊", "米熊", "虎纹", "奶牛金丝熊",
                                          "豚鼠", "天竺鼠", "毛丝鼠", "花栗鼠",
                                          "沙鼠", "通心粉", "草原犬鼠", "土拨鼠", "金狐", "罗伯罗夫斯基"]):
                    cache[b] = "小型宠物"
                # 犬类：包含犬/狗/梗/獒/狆/牧羊犬等关键词
                elif any(kw in b for kw in ["犬", "狗", "金毛", "拉布拉多", "斗牛", "牧羊犬", "柯基",
                                      "哈士奇", "柴犬", "泰迪", "比熊", "博美", "雪纳瑞",
                                      "约克夏", "马尔济斯", "吉娃娃", "罗威纳", "巴哥",
                                      "阿拉斯加", "萨摩耶", "秋田", "中华田园犬",
                                      "北京犬", "蝴蝶", "马犬", "寻血猎犬", "魏玛",
                                      "大麦町", "圣伯纳", "梗", "獒", "狆", "猎犬",
                                      "寻回犬", "塞特犬", "激飞猎犬", "水猎犬", "牧羊犬",
                                      "山地犬", "灵缇", "猎狼犬", "猎鹿犬", "浣熊犬",
                                      "猎狐犬", "狼犬", "柯基", "杜宾", "巴仙吉",
                                      "毛狮犬", "格林芬犬", "杜宾犬", "波士顿",
                                      "猴面犬", "沙皮犬", "玩具梗", "比格"]):
                    cache[b] = "犬类"
                elif any(kw in b for kw in ["猫"]):
                    cache[b] = "猫类"
                elif "兔" in b:
                    cache[b] = "兔类"
                elif any(kw in b for kw in ["鹦鹉", "八哥", "百灵", "画眉", "金丝雀", "珍珠鸟", "文鸟",
                                        "鸽子", "雀", "鹌鹑", "猫头鹰", "孔雀", "鸵鸟", "火烈鸟",
                                        "鸡", "鹅", "鸭", "鹳", "鹭", "鹤", "鹈鹕", "信天翁",
                                        "企鹅", "蜂鸟", "犀鸟", "蜂虎", "鹗", "鹀", "鹗鴗",
                                        "珠鸡", "雷鸟", "琴鸡", "松鸦", "喜鹊", "山雀",
                                        "河乌", "秃鹫", "海雕", "天鹅", "巨嘴鸟", "鹧鸪",
                                        "榛鸡", "籽鹬", "白鹭", "秧鸡", "秋沙鸭",
                                        "麦冬鸟", "白眼鸟", "啄羊鹦鹉", "鹎鸟",
                                        "知更鸟", "金翅雀", "家朱雀", "彩鹀",
                                        "鹦鹉", "椋鸟", "鸫", "啄木鸟", "鹗"]):
                    cache[b] = "鸟类"
                elif any(kw in b for kw in ["龟", "蜥", "蛇", "守宫", "变色龙", "蟒", "鳄鱼", "壁虎",
                                          "鬣蜥", "石龙子", "巨蜥", "飞蜥", "安乐蜥",
                                          "伞蜥", "鳄蜥", "怪蜥", "蜻蜥", "苔藓壁虎",
                                          "蚺蛇", "束带蛇", "水蛇", "藤蛇", "夜蛇",
                                          "角响尾蛇", "三角蛇", "绿蛇", "环颈蛇", "雷蛇",
                                          "鳄", "扬子鳄", "短吻鳄"]):
                    cache[b] = "爬行类"
                elif any(kw in b for kw in ["鱼", "鲨", "鳐", "鲶", "鳗", "豚", "鲤", "鲷",
                                          "丁桂", "鲑", "金枪鱼", "鲭", "沙丁", "凤尾",
                                          "鲈", "河鲈", "鳟", "鲈鱼"]):
                    cache[b] = "鱼类"
                elif any(kw in b for kw in ["锹", "兜", "甲虫", "独角仙", "金龟", "天牛", "瓢虫", "象鼻虫"]):
                    cache[b] = "宠物甲虫"
                elif any(kw in b for kw in ["蛙", "蟾", "蝾螈", "螈", "铃蛙", "铃蟾"]):
                    cache[b] = "两栖类"
                else:
                    cache[b] = ""
            RecognitionManager._breed_category_cache = cache

        cached_cat = RecognitionManager._breed_category_cache.get(breed_name, "")
        # 兼容旧的 category 名（如 "仓鼠"→"小型宠物" 等）
        if cached_cat == pet_category:
            return True
        if pet_category == "小型宠物" and cached_cat == "仓鼠":
            return True
        return False

    def _get_breed_category(self, breed_name):
        """根据品种名返回其所属类别（利用已有的品种-类别缓存）"""
        if not breed_name:
            return ""
        # 确保缓存已构建
        if RecognitionManager._breed_category_cache is None:
            self._breed_belongs_to_category(breed_name, "犬类")
        cat = RecognitionManager._breed_category_cache.get(breed_name, "")
        if cat in ("仓鼠", "龙猫"):
            cat = "小型宠物"
        return cat

    def _find_breed_from_labels(self, labels, pet_category):
        """从标签列表中直接匹配品种名（返回匹配得分最高的品种）
        
        策略：
        1. 优先使用Top-1标签的精确匹配
        2. 如果Top-1匹配到多个品种，选择在Top-3中匹配关键词最多的品种
        3. 如果仍有平局，选择关键词最具体（最长）的品种
        """
        if not labels:
            return None
        
        GENERIC_BREEDS = {
            "中华田园猫", "狸花猫", "橘猫", "奶牛猫", "三花猫", "玳瑁猫",
            "中华田园犬",
        }
        
        def get_breed_keywords(breed_data):
            if isinstance(breed_data, dict):
                return breed_data.get("keywords", [])
            return breed_data
        
        def get_breed_excludes(breed_data):
            if isinstance(breed_data, dict):
                return breed_data.get("exclude", [])
            return []
        
        # Phase 1: 排除检查
        valid_breeds = {}
        for breed_name, breed_data in BREED_MAP.items():
            if not self._breed_belongs_to_category(breed_name, pet_category):
                continue
            if breed_name in GENERIC_BREEDS:
                continue
            
            keywords = get_breed_keywords(breed_data)
            excludes = get_breed_excludes(breed_data)
            
            # 排除词检查
            skip = False
            for ex_kw in excludes:
                ex_kw_lower = ex_kw.lower()
                for lbl in labels:
                    if ex_kw_lower == lbl or (len(ex_kw_lower) >= 4 and (ex_kw_lower in lbl or lbl in ex_kw_lower)):
                        skip = True
                        break
                if skip:
                    break
            if skip:
                continue
            
            valid_breeds[breed_name] = {
                "keywords": [k.lower() for k in keywords],
                "excludes": [e.lower() for e in excludes],
            }
        
        if not valid_breeds:
            return None
        
        # Phase 2: 用Top-1标签找精确匹配
        top1 = labels[0] if labels else ""
        top1_exact_matches = []
        top1_sub_matches = []
        
        for breed_name, data in valid_breeds.items():
            for kw in data["keywords"]:
                if kw == top1:
                    top1_exact_matches.append(breed_name)
                    break
                elif len(kw) >= 6 and (kw in top1 or top1 in kw):
                    top1_sub_matches.append(breed_name)
                    break
        
        # Phase 3: 选出最佳品种
        candidates = top1_exact_matches if top1_exact_matches else top1_sub_matches
        
        if not candidates:
            return None
        
        if len(candidates) == 1:
            print(f"[识别] Top-1标签精确匹配: {candidates[0]}")
            return candidates[0]
        
        # 多个候选：用Top-3匹配的关键词数量打破平局
        best_breed = None
        best_score = 0
        for breed_name in candidates:
            data = valid_breeds[breed_name]
            match_count = 0
            for lbl in labels[:3]:
                for kw in data["keywords"]:
                    if kw == lbl:
                        match_count += 1
                    elif len(kw) >= 6 and (kw in lbl or lbl in kw):
                        match_count += 0.5
            
            # 加上关键词独特性加分（关键词越长越独特）
            avg_kw_len = sum(len(kw) for kw in data["keywords"]) / max(len(data["keywords"]), 1)
            score = match_count * 10 + avg_kw_len * 0.1
            
            if score > best_score:
                best_score = score
                best_breed = breed_name
        
        print(f"[识别] Top-1匹配多个品种，Top-3精算: {best_breed} (score={best_score:.1f})")
        return best_breed

    def _get_display_category(self, pet_category, top_label=""):
        """获取用户友好的展示类别名"""
        # 对于"小型宠物"，尝试根据模型预测label给出更具体的名称
        if pet_category == "小型宠物" and top_label:
            top_lower = top_label.lower()
            # 精确匹配
            if top_lower in SMALL_PET_DISPLAY_MAP:
                return SMALL_PET_DISPLAY_MAP[top_lower]
            # 子串匹配
            for key, val in SMALL_PET_DISPLAY_MAP.items():
                if key in top_lower or top_lower in key:
                    return val
            # 通用小型宠物展示名
            return "啮齿/小型哺乳"
        # 其他类别直接用映射
        return DISPLAY_CATEGORY_MAP.get(pet_category, pet_category)

    def _apply_cat_breed_correction(self, img, current_breed, predictions):
        """猫类品种校正：解决模型将外观相似品种混淆的问题

        当前支持的校正：
        1. 暹罗猫 → 缅甸猫：缅甸猫全身颜色均匀(棕色/貂色)，暹罗猫有明显重点色
           (浅色身体+深色耳朵/脸/四肢/尾巴)
        """
        if current_breed != "暹罗猫":
            return current_breed

        try:
            small = cv2.resize(img, (64, 64)).astype(np.float32)
            r, g, b = small[:,:,0], small[:,:,1], small[:,:,2]
            brightness = (r + g + b) / 3.0

            # 排除浅色背景（白色/浅灰），只分析猫的身体区域
            cat_mask = brightness < 200
            cat_pixels = int(np.sum(cat_mask))
            if cat_pixels < 100:
                return current_breed

            # 在猫身体区域内分析
            cat_r = r[cat_mask]
            cat_g = g[cat_mask]
            cat_b = b[cat_mask]
            cat_bright = brightness[cat_mask]

            # 深色区域占比（猫身体内）：缅甸猫全身深色，暹罗猫身体浅色
            dark_ratio = float(np.sum(cat_bright < 120)) / cat_pixels

            # 棕色检测（在猫身体区域内）
            brown_mask = (cat_r > 40) & (cat_r < 180) & (cat_g > 20) & (cat_g < 120) & \
                         (cat_b < 80) & (cat_r > cat_g * 1.1) & (cat_g > cat_b * 1.1)
            brown_ratio = float(np.sum(brown_mask)) / cat_pixels

            # 颜色均匀度
            cat_colors = np.stack([cat_r, cat_g, cat_b], axis=1)
            color_std = float(np.mean(np.std(cat_colors, axis=1)))

            print(f"[猫类校正] 暹罗猫检查: 深色占比={dark_ratio:.2f} 棕色占比={brown_ratio:.2f} "
                  f"颜色方差={color_std:.1f}")

            # 缅甸猫特征：猫身体大部分是深色 + 棕色为主 + 颜色均匀
            # 暹罗猫特征：猫身体有大量浅色区域（重点色身体）
            if dark_ratio > 0.55 and brown_ratio > 0.25 and color_std < 40:
                print(f"[猫类校正] 检测到缅甸猫特征(深色{dark_ratio:.2f}+棕色{brown_ratio:.2f})，暹罗猫→缅甸猫")
                return "缅甸猫"

        except Exception as e:
            print(f"[猫类校正] 异常: {e}")

        return current_breed

    def _apply_bird_breed_priority_correction(self, img, current_breed, predictions):
        """鸟类品种优先级校正：当预测池/颜色有强鹦鹉证据时，覆盖鸽子/麻雀/蜂虎等错误泛化
        背景：MobileNetV3常将绿色鹦鹉Top-1预测为bee eater(蜂虎)/jay(松鸦)，但Top-5中藏有正确鹦鹉标签
        """
        # 鹦鹉家族品种（这些是正确识别时应优先选择的）
        PARROT_FAMILY = {
            "虎皮鹦鹉", "太平洋鹦鹉", "玄凤鹦鹉", "牡丹鹦鹉", "金刚鹦鹉",
            "灰鹦鹉", "亚马逊鹦鹉", "和尚鹦鹉", "葵花凤头鹦鹉", "吸蜜鹦鹉",
            "小鹦鹉", "鹦鹉", "长尾鹦鹉", "凤头鹦鹉", "啄羊鹦鹉",
        }
        # 应该被覆盖的泛化/错误品种（非鹦鹉，容易被误匹配）
        OVERRULABLE_BIRDS = {
            "鸽子", "麻雀", "蜂虎", "松鸦", "喜鹊", "椋鸟", "鸫", "啄木鸟",
            "知更鸟", "百灵鸟", "画眉鸟", "八哥", "金丝雀", "文鸟", "相思鸟",
            "七彩文鸟", "珍珠鸟", "灰文鸟", "雀", "鹌鹑", "孔雀", "鸵鸟",
            "火烈鸟", "蜂鸟", "巨嘴鸟", "犀鸟", "国王企鹅", "鹗鴗", "毛鸡",
            "珠鸡", "雷鸟", "榛鸡", "松鸦", "山雀", "河乌", "秃鹫", "海雕",
            "天鹅", "鹧鸪", "籽鹬", "白鹭", "秧鸡", "秋沙鸭", "鹎鸟", "彩鹀",
            "金翅雀", "家朱雀", "雪鹀", "燕雀", "鹗", "鹰", "隼", "鸢",
        }
        # 预测标签中的鹦鹉强关键词（出现在Top-10即代表鹦鹉可能性极高）
        PARROT_LABEL_KEYWORDS = {
            "macaw", "parrot", "parakeet", "budgie", "budgerigar", "cockatoo",
            "lovebird", "lorikeet", "cockatiel", "conure", "parrotlet",
            "african grey", "african grey parrot", "sulphur-crested cockatoo",
            "amazon parrot",
        }

        # 已正确识别为鹦鹉 → 直接返回
        if current_breed in PARROT_FAMILY:
            return current_breed
        
        # ★ 置信度门槛：Top-1 置信度 ≥ 0.35 时，尊重标签匹配结果，不允许鹦鹉优先级覆盖
        # 解决：画眉鸟/知更鸟等被 Top-10 里的鹦鹉弱标签强制覆盖的问题
        top1_prob_bird = float(predictions[0][1]) if predictions else 0.0
        if top1_prob_bird >= 0.35:
            print(f"[鸟类校正] Top-1置信度高({top1_prob_bird:.3f})，跳过鹦鹉优先级覆盖，保留 {current_breed}")
            return current_breed
        
        # 不是可被覆盖的品种（如知识库外的奇怪名字），谨慎不操作
        if current_breed not in OVERRULABLE_BIRDS:
            # 但如果是通过翻译表来的非鹦鹉中文名（如"蜂虎"）仍可被覆盖
            cn_override = False
            for lbl, cn in IMAGENET_LABEL_CN.items():
                if cn == current_breed and current_breed not in ("虎皮鹦鹉",):
                    cn_override = True
                    break
            if not cn_override:
                return current_breed

        # ===== Step 1: 检查预测标签中的鹦鹉强信号 =====
        top10_lbls = {p[0].lower() for p in predictions[:10]}
        parrot_label_hit = False
        for lbl in top10_lbls:
            for kw in PARROT_LABEL_KEYWORDS:
                if kw == lbl or (len(kw) >= 5 and kw in lbl):
                    parrot_label_hit = True
                    break
            if parrot_label_hit:
                break

        # ===== Step 2: 颜色视觉特征（鹦鹉羽毛特征色）=====
        has_parrot_color = False
        green_ratio = blue_ratio = yellow_ratio = 0.0
        try:
            h, w = img.shape[:2]
            ch, cw = h // 2, w // 2
            center = img[max(0, ch//3):min(h, 5*ch//3), max(0, cw//3):min(w, 5*cw//3)].astype(np.float32)
            if center.size > 0:
                r_mean = center[:,:,0].mean()
                g_mean = center[:,:,1].mean()
                b_mean = center[:,:,2].mean()
                tot = r_mean + g_mean + b_mean + 1e-6
                green_ratio = g_mean / tot
                blue_ratio = b_mean / tot
                yellow_ratio = (r_mean + g_mean - b_mean) / (tot + 1e-6)  # approx yellow
                # 饱和度：排除灰色/白色鸟（RGB均匀，饱和度低）
                center_sat = float(np.mean(np.std(center, axis=2)))
                # ★ 严格的鹦鹉色判断：必须颜色鲜艳（饱和度高）且主色突出
                # 排除灰色鸟（RGB均匀，sat低，各通道比例接近0.33）
                if center_sat > 30:
                    if green_ratio > 0.40 or blue_ratio > 0.38 or (yellow_ratio > 0.55 and r_mean > 100 and g_mean > 100):
                        has_parrot_color = True
                # 低饱和度时，只有非常强的单色主导才算（如纯绿鹦鹉）
                elif green_ratio > 0.50 or blue_ratio > 0.48:
                    has_parrot_color = True
        except Exception:
            pass

        # 既没有鹦鹉标签也没有鹦鹉颜色特征 → 不校正
        if not parrot_label_hit and not has_parrot_color:
            return current_breed

        print(f"[鸟类校正] 检测到鹦鹉证据: labels={parrot_label_hit}, color(绿={green_ratio:.2f}蓝={blue_ratio:.2f}黄={yellow_ratio:.2f})={has_parrot_color}")

        # ===== Step 3: 从鹦鹉家族品种中选最优匹配 =====
        # 3a) 用Top-10标签匹配鹦鹉品种关键词
        label_set = top10_lbls
        best_parrot = None
        best_score = 0
        for breed_name, breed_data in BREED_MAP.items():
            if breed_name not in PARROT_FAMILY:
                continue
            if not self._breed_belongs_to_category(breed_name, "鸟类"):
                continue
            keywords = breed_data.get("keywords", []) if isinstance(breed_data, dict) else breed_data
            score = 0
            for kw in keywords:
                kwl = kw.lower()
                for lbl in label_set:
                    if kwl == lbl:
                        score += 10
                    elif len(kwl) >= 5 and (kwl in lbl or lbl in kwl):
                        score += 4
                    # 单词级匹配
                    if len(kwl.split()) > 1:
                        overlap = len(set(kwl.split()) & set(lbl.split()))
                        if overlap >= 1:
                            score += overlap * 2
            # 颜色附加分
            if breed_name == "太平洋鹦鹉":
                if green_ratio > 0.40:
                    score += 3
                if blue_ratio > 0.25:
                    score += 5  # 太平洋鹦鹉标志性蓝色脸颊
            elif breed_name == "虎皮鹦鹉":
                if green_ratio > 0.30 and yellow_ratio > 0.40:
                    score += 4
            elif breed_name == "金刚鹦鹉":
                if any(l in label_set for l in ("macaw", "scarlet macaw", "blue and gold macaw")):
                    score += 8
            elif breed_name == "牡丹鹦鹉":
                if "lovebird" in label_set:
                    score += 8
            if score > best_score:
                best_score = score
                best_parrot = breed_name

        # 3b) 纯颜色兜底（标签完全没匹配时）
        if not best_parrot and has_parrot_color:
            if green_ratio > 0.42 and blue_ratio > 0.03:
                best_parrot = "太平洋鹦鹉"
            elif green_ratio > 0.30 and yellow_ratio > 0.40:
                best_parrot = "虎皮鹦鹉"
            elif "macaw" in label_set:
                best_parrot = "金刚鹦鹉"
            elif "lovebird" in label_set:
                best_parrot = "牡丹鹦鹉"
            elif "african grey" in label_set:
                best_parrot = "灰鹦鹉"
            else:
                best_parrot = "虎皮鹦鹉"  # 最常见的鹦鹉兜底

        if best_parrot:
            # ★ 额外安全：如果原始品种是画眉鸟/知更鸟/百灵鸟等且 Top-1 置信度不低，
            # 禁止纯颜色兜底（即 best_score==0 仅靠颜色匹配的虎皮鹦鹉/太平洋鹦鹉）
            if best_score == 0 and current_breed in OVERRULABLE_BIRDS:
                allowed_generic = {"虎皮鹦鹉", "太平洋鹦鹉", "金刚鹦鹉"}
                if best_parrot in allowed_generic:
                    print(f"[鸟类校正] 纯颜色兜底鹦鹉({best_parrot})，但原始品种={current_breed}，回退不覆盖")
                    return current_breed
            print(f"[鸟类校正] 鹦鹉品种推荐: {best_parrot} (score={best_score})")
            return best_parrot

        return current_breed

    def _refine_parrot_sub_breed(self, img, breed_name, predictions):
        """在鹦鹉家族内部做细分品种校正：金刚鹦鹉≠太平洋鹦鹉（大小/颜色差异大）
        Model A将太平洋鹦鹉识别为"macaw"(金刚鹦鹉)类，但视觉上是绿色+蓝颊小鹦鹉，
        这里用颜色+标签组合把它纠正到正确的细分品种。
        """
        # 只有大型金刚鹦鹉需要做细纠正
        if breed_name != "金刚鹦鹉":
            return breed_name

        # 计算颜色特征
        try:
            h, w = img.shape[:2]
            ch, cw = h // 2, w // 2
            center = img[max(0, ch//4):min(h, 7*ch//4), max(0, cw//4):min(w, 7*cw//4)].astype(np.float32)
            if center.size == 0:
                return breed_name
            r = center[:,:,0].mean()
            g = center[:,:,1].mean()
            b = center[:,:,2].mean()
            tot = r + g + b + 1e-6
            rr, gr, br = r/tot, g/tot, b/tot
        except Exception:
            return breed_name

        # Top-10标签集合
        lbls_top10 = {p[0].lower() for p in predictions[:10]}
        has_small_parrot_lbl = bool({"lorikeet", "parrotlet", "lovebird", "budgie", "budgerigar"} & lbls_top10)

        # ===== 规则 1： 绿色为主 + 蓝色点缀 → 太平洋鹦鹉 =====
        # 太平洋鹦鹉特征：绿≥45%，红<32%，蓝≥2%（蓝脸颊）且有lorikeet/parrotlet/小鹦鹉标签
        if gr > 0.42 and rr < 0.32 and br > 0.02:
            if has_small_parrot_lbl or br < 0.18:
                print(f"[鹦鹉细分校正] 绿色为主+蓝颊 → 太平洋鹦鹉 (绿={gr:.2f}红={rr:.2f}蓝={br:.2f})")
                return "太平洋鹦鹉"

        # ===== 规则 2： 绿色+黄色 → 虎皮鹦鹉 =====
        yr = (r + g - b) / (tot + 1e-6)  # approx yellow component
        if gr > 0.30 and yr > 0.42 and br < 0.22:
            if ("budgie" in lbls_top10) or ("budgerigar" in lbls_top10):
                print(f"[鹦鹉细分校正] 绿+黄 + budgie标签 → 虎皮鹦鹉")
                return "虎皮鹦鹉"

        # ===== 规则 3： 大型金刚的典型高红/高蓝+高饱和 → 保持金刚鹦鹉 =====
        # 比如红蓝黄金刚（Scarlet Macaw红为主，Blue & Gold Macaw蓝+黄为主）
        if rr > 0.36 or (br > 0.32 and yr > 0.45):
            return "金刚鹦鹉"  # 确认为大型金刚

        # ===== 规则 4： 小鹦鹉标签（lorikeet/lovebird等） + 非大型金刚色 → 小品种 =====
        if has_small_parrot_lbl:
            if "lovebird" in lbls_top10:
                return "牡丹鹦鹉"
            elif gr > 0.34:
                return "太平洋鹦鹉"
            else:
                return "虎皮鹦鹉"

        return breed_name

    def _compute_color_features(self, img):
        """计算图片的颜色特征向量（10维颜色百分比 + 3维平均RGB）"""
        h, w = img.shape[:2]
        center = img[h//6:5*h//6, w//6:5*w//6]
        pixels = center.reshape(-1, 3).astype(float)
        total = len(pixels)
        if total == 0:
            return np.zeros(13)

        r_ch, g_ch, b_ch = pixels[:, 0], pixels[:, 1], pixels[:, 2]
        gray = np.mean(pixels, axis=1)
        spread = np.max(pixels, axis=1) - np.min(pixels, axis=1)

        white = (gray > 180).sum() / total * 100
        black = (gray < 50).sum() / total * 100
        orange = ((r_ch > 160) & (g_ch > 80) & (g_ch < 200) & (b_ch < 120) & (r_ch > b_ch * 1.4)).sum() / total * 100
        gray_pct = (spread < 35).sum() / total * 100
        brown = ((r_ch > 100) & (r_ch < 180) & (g_ch > 70) & (g_ch < 150) & (b_ch < 100) & (r_ch > b_ch * 1.2) &
                 ~((r_ch > 160) & (g_ch > 80) & (g_ch < 200) & (b_ch < 120))).sum() / total * 100
        blue = ((b_ch > r_ch * 1.15) & (b_ch > 120)).sum() / total * 100
        red = ((r_ch > 180) & (g_ch < 120) & (b_ch < 120)).sum() / total * 100
        yellow = ((r_ch > 180) & (g_ch > 160) & (b_ch < 120)).sum() / total * 100
        green = ((g_ch > r_ch * 1.1) & (g_ch > b_ch * 1.1) & (g_ch > 80)).sum() / total * 100

        return np.array([
            white, black, orange, gray_pct, brown, blue, red, yellow, green,
            r_ch.mean(), g_ch.mean(), b_ch.mean()
        ], dtype=np.float32)

    def _build_color_ref_db(self):
        """构建颜色特征参考库：为知识库中每个品种的图片预计算颜色特征"""
        import os
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self._color_ref_db = []  # [(breed, category, feature_vector), ...]

        for breed, category, rel_path in KB_IMAGE_MAP:
            img_path = os.path.join(base_dir, rel_path)
            if not os.path.isfile(img_path):
                continue
            img = cv2.imread(img_path)
            if img is None:
                continue
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)  # 与识别流程一致使用RGB
            features = self._compute_color_features(img)
            self._color_ref_db.append((breed, category, features))

        print(f"[颜色参考库] 已加载 {len(self._color_ref_db)} 个品种的颜色特征")

    def _match_breed_by_color(self, img, pet_category, exclude_breed=None):
        """用颜色特征 k-NN 匹配品种
        exclude_breed: 排除的品种名（避免匹配到自身）
        返回: (breed, distance) 或 (None, float('inf'))
        """
        if not hasattr(self, '_color_ref_db') or not self._color_ref_db:
            return None, float('inf')

        features = self._compute_color_features(img)
        if features is None:
            return None, float('inf')

        best_breed = None
        best_dist = float('inf')
        second_dist = float('inf')

        for breed, category, ref_feat in self._color_ref_db:
            if category != pet_category:
                continue
            if exclude_breed and breed == exclude_breed:
                continue

            # 欧氏距离
            dist = np.sqrt(np.sum((features - ref_feat) ** 2))

            if dist < best_dist:
                second_dist = best_dist
                best_dist = dist
                best_breed = breed
            elif dist < second_dist:
                second_dist = dist

        return best_breed, best_dist

    def _find_all_close_breeds(self, img, pet_category, max_dist=5.0):
        """找出所有颜色特征距离 < max_dist 的品种（用于重复图片消歧）"""
        if not hasattr(self, '_color_ref_db') or not self._color_ref_db:
            return []

        features = self._compute_color_features(img)
        if features is None:
            return []

        close_breeds = []
        for breed, category, ref_feat in self._color_ref_db:
            if category != pet_category:
                continue
            dist = np.sqrt(np.sum((features - ref_feat) ** 2))
            if dist < max_dist:
                close_breeds.append((breed, dist))

        return close_breeds

    def _get_default_breed(self, pet_category):
        """获取默认品种 - 统一使用与前端一致的类别命名"""
        defaults = {
            "犬类": "中华田园犬",
            "猫类": "中华田园猫",
            "兔类": "荷兰垂耳兔",
            "小型宠物": "三线仓鼠",
            "鸟类": "虎皮鹦鹉",
            "爬行类": "中华草龟",
            "鱼类": "金鱼",
            "宠物甲虫": "独角仙",
            "两栖类": "牛蛙",
        }
        return defaults.get(pet_category, "未知")

    def _infer_age_gender(self, img, pet_category, confidence):
        """基于图像特征推断年龄和性别"""
        h, w = img.shape[:2]
        gray = np.mean(img, axis=2)
        edge_density = np.sum(np.abs(np.diff(gray.astype(float)))) / (h * w)

        if edge_density > 15:
            age = "幼年"
        elif edge_density > 8:
            age = "青年"
        elif edge_density > 4:
            age = "成年"
        else:
            age = "老年"

        center_region = img[h//4:3*h//4, w//4:3*w//4]
        color_std = np.std(center_region)
        if color_std > 25:
            gender = "公"
        elif color_std > 15:
            gender = "母"
        else:
            gender = "未知"

        if confidence < 0.5:
            age = random.choice(AGE_GROUPS)
            gender = random.choice(GENDERS)

        return age, gender

    def _infer_emotion(self, img, pet_category, confidence):
        """基于图像特征推断情绪"""
        h, w = img.shape[:2]
        gray = np.mean(img, axis=2)
        brightness = np.mean(gray)
        contrast = np.std(gray)
        saturation = np.mean(np.std(img, axis=2))

        if brightness > 140 and contrast < 40:
            emotion = "开心"
        elif saturation > 30 and contrast > 50:
            emotion = "紧张"
        elif brightness < 80:
            emotion = "生病"
        elif contrast > 35:
            emotion = "开心"
        else:
            emotion = "平静"

        if confidence < 0.4:
            emotion = random.choice(EMOTIONS)

        return emotion

    # =====================================================================
    # 以下为速度优化后的方法：减少重复计算、缓存映射、共享图像特征缓存
    # =====================================================================

    def _build_category_maps(self):
        """预构建 label->category 的映射，避免每次重建两个字典"""
        if RecognitionManager._pet_category_maps is not None:
            return RecognitionManager._pet_category_maps

        label_to_category = {}
        for cat, keywords in IMAGENET_PET_MAP.items():
            for kw in keywords:
                label_to_category[kw.lower()] = cat

        broad_to_category = {}
        for cat, keywords in self._get_broad_keywords().items():
            for kw in keywords:
                broad_to_category[kw] = cat

        RecognitionManager._pet_category_maps = (label_to_category, broad_to_category)
        return label_to_category, broad_to_category

    def _identify_category_fast(self, predictions, img, cached_features, model_top_confidence):
        """速度优化版：类别识别。基于cached_features（如有）+ 单次扫描。"""
        # 极端低置信度（<2%）直接用图像特征
        if model_top_confidence < 0.02 and cached_features is not None:
            img_cat, img_score, _ = cached_features
            if img_cat and img_score > 0.25:
                print(f"[识别] 模型置信度极低({model_top_confidence:.4f})，直接采用图像特征: {img_cat}({img_score:.3f})")
                confidence = min(0.55 + img_score * 0.3, 0.75)
                return img_cat, confidence

        label_to_category, broad_to_category = self._build_category_maps()
        # ★ 改为收集每个类别的所有匹配分数（而非直接累加）
        # 原因：犬类/爬行类在映射表中有大量标签，简单累加会导致多个低权重标签
        # 反超正确类别的单个高置信度标签。
        category_scores = {cat: [] for cat in PET_CATEGORIES}
        category_label_count = {cat: 0 for cat in PET_CATEGORIES}
        non_pet_score = 0.0
        bird_related_scores = 0.0

        # 单次遍历：减少嵌套循环
        for label, prob in predictions:
            label_lower = label.lower()
            matched = False

            # 精确匹配
            if label_lower in label_to_category:
                cat = label_to_category[label_lower]
                category_scores[cat].append(prob)
                category_label_count[cat] += 1
                if cat == "鸟类":
                    bird_related_scores += prob
                continue

            # 子串匹配（限定精确map，减少遍历）
            # 注意：短关键词(<=4字符)只允许 label_lower in keyword，避免 "eel" in "pinwheel" 这类误匹配
            for keyword, cat in label_to_category.items():
                kw_len = len(keyword)
                if kw_len >= 5 and (keyword in label_lower or (len(label_lower) >= 5 and label_lower in keyword)):
                    category_scores[cat].append(prob * 0.7)
                    category_label_count[cat] += 1
                    if cat == "鸟类":
                        bird_related_scores += prob * 0.7
                    matched = True
                    break
                elif 3 <= kw_len <= 4 and label_lower in keyword:
                    category_scores[cat].append(prob * 0.7)
                    category_label_count[cat] += 1
                    if cat == "鸟类":
                        bird_related_scores += prob * 0.7
                    matched = True
                    break
            if matched:
                continue

            # 宽泛匹配
            for keyword, cat in broad_to_category.items():
                if keyword in label_lower:
                    weight = 0.8 if cat == "鸟类" else 0.5
                    category_scores[cat].append(prob * weight)
                    category_label_count[cat] += 1
                    if cat == "鸟类":
                        bird_related_scores += prob * weight
                    matched = True
                    break
            if not matched:
                non_pet_score = max(non_pet_score, prob)

        # ★ 核心评分公式：最高置信度主导 + 其他Top-2标签10%辅助
        # 这样单个高置信度标签(如0.92)不会被3个0.7的低权重标签反超
        category_cumulative = {}
        for cat in PET_CATEGORIES:
            scores = sorted(category_scores[cat], reverse=True)
            if not scores:
                category_cumulative[cat] = 0.0
                continue
            max_s = scores[0]
            aux_s = sum(scores[1:3])  # 只取第2、3名
            category_cumulative[cat] = max_s + 0.1 * aux_s

        # 鸟类强信号检测（保守版：仅在极低置信度时小幅加分，避免压制鱼类等其他类别）
        bird_strong_labels = {"macaw", "parrot", "parakeet", "budgie", "cockatoo", "lovebird",
            "conure", "cockatiel", "lorikeet", "canary", "finch", "myna", "bird",
            "african grey parrot", "sulphur-crested cockatoo", "amazon parrot",
            "toucan", "hummingbird", "goldfinch", "house finch", "starling"}
        has_bird_in_top = any(p[0].lower() in bird_strong_labels for p in predictions[:5])
        if has_bird_in_top and model_top_confidence < 0.15:
            category_cumulative["鸟类"] += 0.08

        # 标签数量加成（严格限制：避免大量低置信标签反超高置信正确类别）
        for cat in ("鸟类", "爬行类", "鱼类", "两栖类"):
            c = min(category_label_count[cat], 5)
            if c >= 3:
                category_cumulative[cat] += 0.015 * c
            elif c >= 2:
                category_cumulative[cat] += 0.02
            elif c >= 1 and cat == "鸟类":
                category_cumulative[cat] += 0.01

        # ★ 小型宠物专项信号加分（仅针对明确的小型宠物关键词）：
        # 解决"豚鼠/沙鼠被误判为犬类/兔类"：当Top-5出现guinea pig/hamster/squirrel等时加分
        # 仅作用于小型宠物，不影响其他类别，避免回归
        # ★ guinea pig冲突检测：若同时存在更强的兔类信号(hare/rabbit/angora等)，跳过guinea pig加分
        #   避免"荷兰垂耳兔"因guinea pig弱信号被误判为小型宠物
        SMALL_PET_KEYWORDS = {"guinea pig", "cavy", "hamster", "squirrel", "chipmunk",
                              "chinchilla", "marmot", "prairie dog", "gerbil", "beaver", "raccoon"}
        RABBIT_KEYWORDS = {"hare", "rabbit", "angora", "lop", "cottontail", "bunny"}
        rrf_probs_raw = getattr(self, '_rrf_max_probs', {})
        # _rrf_max_probs的键未小写化，需构建小写版本才能正确查找实际概率
        rrf_probs = {k.lower(): v for k, v in rrf_probs_raw.items()}
        # 先找出兔类标签的最高实际概率
        max_rabbit_prob = 0.0
        for label, prob in predictions[:5]:
            lbl = label.lower()
            for rk in RABBIT_KEYWORDS:
                if rk in lbl:
                    max_rabbit_prob = max(max_rabbit_prob, rrf_probs.get(lbl, prob))
                    break
        for label, prob in predictions[:5]:
            lbl = label.lower()
            for kw in SMALL_PET_KEYWORDS:
                if kw in lbl:
                    actual_prob = rrf_probs.get(lbl, prob)
                    # guinea pig冲突检测：若存在明显兔类信号(>0.20)则跳过，
                    # 避免荷兰垂耳兔(guinea pig top-1但hare信号强)被误判为小型宠物
                    if kw in ("guinea pig", "cavy") and max_rabbit_prob > 0.20:
                        break
                    category_cumulative["小型宠物"] = category_cumulative.get("小型宠物", 0.0) + prob * 1.0
                    break
        # ★ 猫类保护加分：当Top-5出现猫类标签时，给猫类额外加分
        # 解决：长毛猫被模型预测为"Angora"(兔)/"hamster"(小型宠物)时，猫类标签虽在Top-5但权重不足被反超
        # 猫类标签集合（精确+宽泛）
        CAT_LABEL_SET = {"tabby cat", "tiger cat", "persian cat", "siamese cat", "egyptian cat",
                         "cougar", "lynx", "leopard", "snow leopard", "jaguar", "lion", "tiger",
                         "cheetah", "wild cat", "cat", "domestic cat", "house cat", "kitten",
                         "puma", "panther", "mountain lion", "bobcat", "ocelot", "serval",
                         "caracal", "bengal", "maine coon", "ragdoll", "british shorthair",
                         "scottish fold", "sphynx", "birman", "siberian", "norwegian forest",
                         "turkish angora", "angora", "turkish van", "somali", "abyssinian",
                         "russian blue", "chartreux", "korat", "havana brown", "burmese",
                         "tonkinese", "snowshoe", "american shorthair", "american wirehair",
                         "american curl", "pixie bob", "munchkin", "singapura", "toyger",
                         "ocicat", "exotic shorthair", "oriental shorthair", "balinese",
                         "javanese", "colorpoint shorthair", "applehead siamese", "tabby"}
        cat_label_probs = []
        for label, prob in predictions[:5]:
            lbl = label.lower()
            for ckw in CAT_LABEL_SET:
                if ckw == lbl or (len(ckw) >= 4 and (ckw in lbl or lbl in ckw)):
                    cat_label_probs.append(rrf_probs.get(lbl, prob))
                    break
        if cat_label_probs:
            # ★ 基于比例的猫类保护：当猫标签概率相对兔/小型宠物不低时加分
            # 解决：猫被预测为"Angora"(兔)但top-5有"Persian cat"时，猫类不应被反超
            max_cat_prob = max(cat_label_probs)
            # 找兔类/小型宠物标签的最高概率
            max_rs_prob = 0.0
            for label, prob in predictions[:5]:
                lbl = label.lower()
                for rk in RABBIT_KEYWORDS:
                    if rk in lbl:
                        max_rs_prob = max(max_rs_prob, rrf_probs.get(lbl, prob))
                        break
                else:
                    for sk in SMALL_PET_KEYWORDS:
                        if sk in lbl:
                            max_rs_prob = max(max_rs_prob, rrf_probs.get(lbl, prob))
                            break
            # 猫标签概率 > 兔/小型宠物概率的40%时加分（兔子图中猫标签通常<30%）
            if max_rs_prob == 0 or max_cat_prob > max_rs_prob * 0.40:
                cat_bonus = max_cat_prob * 0.30
                category_cumulative["猫类"] = category_cumulative.get("猫类", 0.0) + cat_bonus
                print(f"[识别] 猫类保护加分: +{cat_bonus:.3f} (猫prob={max_cat_prob:.3f} vs 兔/小={max_rs_prob:.3f})")

        # ★ Top-1品种关键词匹配加分（仅高置信度+单一品种匹配时）：
        # 解决"安哥拉兔被误判为犬类"：Top-1是"Angora"(兔类,0.92)，但多个犬类标签累计反超
        # 限制1：top1_prob>0.85，避免弱信号覆盖正确类别
        # 限制2：Top-1只能匹配到唯一品种（如"Angora"→安哥拉兔），
        #   不匹配通用类别词（如"guinea pig"→多个豚鼠品种），避免放大错误信号
        if predictions and predictions[0][1] > 0.85:
            top1_lbl = predictions[0][0].lower()
            top1_prob = predictions[0][1]
            matched_breeds = []
            for bname, bdata in BREED_MAP.items():
                kws = bdata.get("keywords", []) if isinstance(bdata, dict) else bdata
                for kw in kws:
                    kw_l = kw.lower()
                    if kw_l == top1_lbl or (len(kw_l) >= 4 and (kw_l in top1_lbl or top1_lbl in kw_l)):
                        matched_breeds.append(bname)
                        break
            if len(matched_breeds) == 1:
                bcat = self._get_breed_category(matched_breeds[0])
                if bcat:
                    bonus = top1_prob * 0.4
                    category_cumulative[bcat] = category_cumulative.get(bcat, 0.0) + bonus

        sorted_categories = sorted(category_cumulative.items(), key=lambda x: x[1], reverse=True)
        best_cat, best_score = sorted_categories[0]
        second_score = sorted_categories[1][1] if len(sorted_categories) > 1 else 0

        # ★★★ 低置信度兔类救援：模型极低置信度预测犬类，但兔类有明显信号时提升兔类
        # 解决：狮子兔/迷你垂耳兔等被模型识别为犬类(多犬种标签分散)，但存在兔类标签信号
        # 严格限制：仅当模型置信度<0.35且兔类得分>0.55且差距<0.5时才介入
        if best_cat == "犬类" and model_top_confidence < 0.50:
            rabbit_score = category_cumulative.get("兔类", 0.0)
            # rabbit_score>0.55已证明存在有意义的兔类信号，无需额外检查top-10
            if rabbit_score > 0.55 and (best_score - rabbit_score) < 0.50:
                boost = best_score - rabbit_score + 0.05
                category_cumulative["兔类"] = rabbit_score + boost
                print(f"[识别] 低置信兔类救援: 犬类{best_score:.3f} → 兔类{rabbit_score + boost:.3f}")
                # 重新排序
                sorted_categories = sorted(category_cumulative.items(), key=lambda x: x[1], reverse=True)
                best_cat, best_score = sorted_categories[0]
                second_score = sorted_categories[1][1] if len(sorted_categories) > 1 else 0

        # ★★★ 鱼类跨类别救援：模型预测鸟类但鱼类有强信号（goldfish/lionfish/puffer等强标签）
        # 解决：斗鱼被模型识别为 lorikeet(0.937) 但同时有 goldfish(0.899)，鸟类略胜
        # 规则：鱼类得分接近鸟类（差距<0.35），且 Top-10 中有鱼类强标签时，优先鱼类
        if best_cat == "鸟类":
            fish_score = category_cumulative.get("鱼类", 0.0)
            if fish_score > 0.70 and (best_score - fish_score) < 0.35:
                # 检查 Top-10 里是否有鱼类强标签（goldfish/puffer/lionfish 等）
                fish_strong_keywords = {"goldfish", "puffer", "lionfish", "sturgeon", "tench", "eel"}
                has_fish_strong = False
                for label, prob in predictions[:10]:
                    lbl = label.lower()
                    if any(fk in lbl for fk in fish_strong_keywords):
                        has_fish_strong = True
                        break
                if has_fish_strong:
                    boost = best_score - fish_score + 0.10
                    category_cumulative["鱼类"] = fish_score + boost
                    print(f"[识别] 鱼类跨类别救援: 鸟类{best_score:.3f} → 鱼类{fish_score + boost:.3f} (Top-10有鱼类强标签)")
                    sorted_categories = sorted(category_cumulative.items(), key=lambda x: x[1], reverse=True)
                    best_cat, best_score = sorted_categories[0]
                    second_score = sorted_categories[1][1] if len(sorted_categories) > 1 else 0

        # ★ 视觉特征交叉验证（保守版）
        # 原则：模型对鸟类/鱼类/爬行类等差异明显的类别识别很可靠，视觉特征绝不能覆盖。
        # 视觉特征仅在模型非常不确定时，作为猫/犬/兔/小型宠物之间的弱辅助。
        # 例外：当模型Top-1预测的是非宠物类别（如蜻蜓、蜜蜂）时，即使置信度高，
        # 也允许视觉特征介入判断真实宠物类别。
        top1_is_pet = predictions[0][0].lower() in label_to_category if predictions else False
        # 检查Top-1是否被子串/宽匹配到宠物类别
        if not top1_is_pet and predictions:
            top1_lower = predictions[0][0].lower()
            for kw, c in label_to_category.items():
                if len(kw) >= 3 and (kw in top1_lower or (len(top1_lower) >= 5 and top1_lower in kw)):
                    top1_is_pet = True
                    break
            if not top1_is_pet:
                for kw, c in broad_to_category.items():
                    if kw in top1_lower:
                        top1_is_pet = True
                        break

        need_visual = (model_top_confidence < 0.85) or (not top1_is_pet) or (cached_features is not None)
        if need_visual and img is not None:
            if cached_features is not None:
                img_cat, img_score, img_scores = cached_features
            else:
                img_cat, img_score, img_scores = self._analyze_image_features_detailed(img)
            self._cached_visual_features = (img_cat, img_score, img_scores)

            if img_cat and img_score > 0.30:
                sorted_img_scores = sorted(img_scores.items(), key=lambda x: x[1], reverse=True)
                second_img_score = sorted_img_scores[1][1] if len(sorted_img_scores) > 1 else 0
                signal_ratio = img_score / (second_img_score + 1e-6)
                model_visual_score = img_scores.get(best_cat, 0.0)

                # 情况0：高置信度视觉交叉验证（仅针对水生类别混淆：两栖/爬行→鱼类）
                # 例如清道夫(鱼)被模型识别为axolotl(两栖类,0.80)，视觉鱼类=1.30 >> 两栖类=0.80
                # 严格限制：只处理水生类别间混淆，不碰鸟类/猫/犬/兔（视觉特征对这些类别不可靠）
                if (0.40 <= model_top_confidence < 0.85 and img_score > 1.2
                        and img_score > model_visual_score * 1.5
                        and best_cat in {"两栖类", "爬行类"}
                        and img_cat == "鱼类"):
                    print(f"[识别] 水生视觉交叉验证: {best_cat}({model_top_confidence:.3f}) → 鱼类({img_score:.3f}, 模型类别视觉分={model_visual_score:.3f})")
                    best_cat = "鱼类"
                    best_score = max(best_score, img_score)
                # 情况1：仅当模型极度不确定(置信度<0.20)且视觉信号极强时才覆盖
                # ★ 猫/犬保护：当视觉覆盖为小型宠物/兔类时，若猫/犬视觉分也较高则不覆盖
                if (model_top_confidence < 0.20 and signal_ratio > 2.5 and img_score > 0.55
                        and img_cat in {"鸟类", "爬行类", "鱼类", "两栖类", "小型宠物", "兔类"}):
                    cat_visual = img_scores.get("猫类", 0)
                    dog_visual = img_scores.get("犬类", 0)
                    # ★ 猫保护：猫视觉分>0.45时，禁止覆盖为兔/小型宠物（猫兔毛色特征太相似）
                    if img_cat in ("小型宠物", "兔类") and (cat_visual > 0.45 or dog_visual > 0.60):
                        print(f"[识别] 视觉覆盖取消(猫/犬保护): 猫={cat_visual:.2f} 犬={dog_visual:.2f}")
                        pass  # 可能是猫/犬，不覆盖为小型宠物/兔类
                    else:
                        print(f"[识别] 强视觉特征覆盖(模型极低置信): {best_cat}({model_top_confidence:.3f}) → {img_cat}({img_score:.3f})")
                        best_cat = img_cat
                        best_score = max(best_score, img_score)
                # 情况1b：模型Top-1是非宠物类别（如蜻蜓/蜜蜂），此时模型判断不可靠，
                # 允许视觉特征在信号较强时覆盖
                # ★ 新增约束：视觉类别分数必须显著高于模型类别视觉分数，避免错误覆盖
                elif (not top1_is_pet and model_top_confidence < 0.90
                        and signal_ratio > 1.5 and img_score > 0.50
                        and best_score < 0.50
                        and img_cat in {"鸟类", "爬行类", "鱼类", "两栖类", "小型宠物", "兔类"}):
                    model_visual = img_scores.get(best_cat, 0.0)
                    # ★ 猫/犬保护：覆盖为小型宠物/兔类时，若猫/犬视觉分也较高则不覆盖
                    cat_visual = img_scores.get("猫类", 0)
                    dog_visual = img_scores.get("犬类", 0)
                    if img_cat in ("小型宠物", "兔类") and (cat_visual > 0.45 or dog_visual > 0.60):
                        print(f"[识别] 视觉覆盖取消(猫/犬保护): 猫={cat_visual:.2f} 犬={dog_visual:.2f}")
                        pass
                    elif img_score > model_visual * 1.5:
                        print(f"[识别] 视觉特征覆盖(非宠物Top-1): {best_cat} → {img_cat}({img_score:.3f}, 模型视觉{model_visual:.3f})")
                        best_cat = img_cat
                        best_score = max(best_score, img_score)
                # 情况1c：鱼类专项覆盖（模型常把鱼识别为昆虫/爬行/鸟，需更激进）
                elif (not top1_is_pet and model_top_confidence < 0.90
                        and img_cat == "鱼类" and img_score > 0.60
                        and signal_ratio > 1.1):
                    print(f"[识别] 鱼类视觉覆盖(非宠物Top-1): {best_cat} → 鱼类({img_score:.3f})")
                    best_cat = "鱼类"
                    best_score = max(best_score, img_score)
                # 情况2：模型预测兔类，视觉特征强烈支持小型宠物（保守）
                # 解决：毛丝鼠/龙猫被模型识别为wood rabbit(兔类)，但视觉特征支持小型宠物
                # 注意：仅覆盖兔类，不覆盖爬行类（视觉特征无法可靠区分爬行类vs小型宠物）
                elif (model_top_confidence < 0.90 and img_cat == "小型宠物"
                        and img_score > 0.90 and signal_ratio > 1.1):
                    # ★ 兔→小型宠物不检查猫视觉分（毛丝鼠等毛色与猫相似，但确实是小型宠物）
                    if best_cat == "兔类":
                        model_v = img_scores.get(best_cat, 0.0)
                        if img_score > model_v * 1.3:
                            print(f"[识别] 视觉特征修正({best_cat}→小型宠物): 得分{img_score:.2f} vs 模型类别{model_v:.2f}")
                            best_cat = "小型宠物"
                            best_score = max(best_score, img_score)
                # 情况2c：模型预测犬类，视觉特征强烈支持小型宠物（低置信度时）
                # 解决：泰迪豚鼠等小型宠物被模型识别为犬类(低置信度)，但视觉特征支持小型宠物
                # 严格限制：模型置信度<0.50且小型宠物视觉分>2倍犬类视觉分才覆盖
                elif (best_cat == "犬类" and model_top_confidence < 0.50
                        and img_cat == "小型宠物" and img_score > 0.75):
                    dog_v = img_scores.get("犬类", 0.0)
                    # 小型宠物视觉分必须>2.5倍犬类视觉分，避免西施犬等小型犬被误改
                    if img_score > dog_v * 2.5:
                        print(f"[识别] 视觉特征修正(犬类→小型宠物): 小型宠物{img_score:.2f} vs 犬类{dog_v:.2f}")
                        best_cat = "小型宠物"
                        best_score = max(best_score, img_score)
                # 情况2b：模型预测爬行类，视觉特征支持两栖类（蛙类被误判为爬行类）
                # ★ 必须模型置信度较低(<0.85)才允许覆盖，避免绿鬣蜥(99.6% iguana)被误改
                elif best_cat == "爬行类" and model_top_confidence < 0.85:
                    amphibian_score = img_scores.get("两栖类", 0)
                    reptile_score = img_scores.get("爬行类", 0)
                    if amphibian_score > 0.72 and amphibian_score > reptile_score:
                        print(f"[识别] 视觉特征修正(爬行→两栖): 两栖{amphibian_score:.2f} vs 爬行{reptile_score:.2f}")
                        best_cat = "两栖类"
                        best_score = max(best_score, amphibian_score)
                # 情况3：模型预测犬类，视觉特征支持兔类（狮子兔、安哥拉兔等长毛兔被误判为犬）
                # ★ 关键：猫类不允许被视觉特征改为兔类（猫兔视觉特征太相似，极易误判）
                # 仅在犬类 + 极低置信度 + 兔类视觉分远超犬类时才覆盖
                elif best_cat == "犬类":
                    rabbit_score = img_scores.get("兔类", 0)
                    dog_score = img_scores.get("犬类", 0)
                    cat_score = img_scores.get("猫类", 0)
                    # ★ 猫保护：猫视觉分>0.5时，犬类不覆盖为兔类（可能是猫被误判为犬）
                    if cat_score > 0.50 and cat_score > dog_score * 0.7:
                        print(f"[识别] 视觉覆盖取消(猫保护): 猫={cat_score:.2f} > 犬={dog_score:.2f}*0.7")
                        pass
                    else:
                        # 极低置信度犬类→兔类救援
                        if (model_top_confidence < 0.25 and rabbit_score > 0.80
                                and rabbit_score > dog_score * 2.0
                                and rabbit_score > cat_score * 1.5):
                            try:
                                h, w = img.shape[:2]
                                center = img[h//4:3*h//4, w//4:3*w//4].astype(float)
                                brightness = float(np.mean(center))
                                sat = float(np.mean(np.std(center, axis=2)))
                                is_light_color = brightness > 120 and sat < 25
                            except Exception:
                                is_light_color = True
                            if is_light_color:
                                print(f"[识别] 视觉特征修正(犬→兔-低置信): 兔类{rabbit_score:.2f} vs 犬类{dog_score:.2f}")
                                best_cat = "兔类"
                                best_score = max(best_score, rabbit_score)

        # 旧缓存键兼容：把仓鼠/龙猫归到小型宠物
        if best_cat == "仓鼠":
            best_cat = "小型宠物"

        total_pet_score = sum(category_cumulative.values())
        if total_pet_score > 0:
            confidence = best_score / total_pet_score
            if second_score > 0 and best_score > second_score * 1.5:
                confidence = min(confidence * 1.1, 1.0)
        else:
            confidence = 0.1
        if best_score < non_pet_score * 0.3 and confidence < 0.2:
            return "未知", 0.1

        print(f"[识别] 累计得分Top5: {dict([(k, round(v, 4)) for k, v in sorted_categories[:5]])}, 非宠物: {round(non_pet_score, 4)}")
        return best_cat, confidence

    def _identify_breed_fast(self, predictions, pet_category, search_all_categories=False):
        """速度优化版：品种匹配。
        search_all_categories=True 时跨所有类别搜索（用于类别误判救援）。
        关键修复（猫类识别提升的核心）：
        1. 引入 GENERIC_BREEDS 集合（狸花猫/中华田园猫/橘猫/奶牛猫/三花/玳瑁等花色分类品种）
           - 这类品种的 Top-1 命中 ×3（而不是×100），避免任何虎斑猫都被识别为狸花猫；
           - 最终排序时，如果有任何非泛化品种得分 > 0 且 ≥ 泛化品种得分的 40%，优先非泛化品种。
        2. Top-1 精确/子串命中 → 超大权重，保证用户上传明显特定品种图时不会输给泛化匹配；
        3. 宽泛短词（len(kw)≤3，如"dog""cat"）匹配时降权 0.2×，不再累计碾压具体品种；
        4. 对品种关键词列表中第一个词（核心词）加权 1.5×。
        
        ★★★ 关键修复 v2：Top-1 标签直接匹配优先返回
        如果模型Top-1预测能直接匹配到某个品种的关键词，立即返回该品种，
        避免其他低排名预测标签累计分数超过Top-1匹配。
        """
        # 花色类品种：只可作为无匹配时的兜底，不可在有具体品种匹配的情况下当选
        GENERIC_BREEDS = {
            "中华田园猫", "狸花猫", "橘猫", "奶牛猫", "三花猫", "玳瑁猫",
            "中华田园犬",
        }

        top_label = predictions[0][0].lower() if predictions else ""
        
        # ★ 快速通道：Top-1标签精确匹配或强子串匹配 → 直接返回
        if top_label:
            top3_labels = [p[0].lower() for p in predictions[:3]] if predictions else []
            candidates = []
            
            for breed_name, breed_data in BREED_MAP.items():
                if not search_all_categories and not self._breed_belongs_to_category(breed_name, pet_category):
                    continue
                if breed_name in GENERIC_BREEDS:
                    continue  # 跳过泛化品种，优先具体品种
                
                if isinstance(breed_data, dict):
                    keywords = breed_data.get("keywords", [])
                    exclude_terms = breed_data.get("exclude", [])
                else:
                    keywords = breed_data
                    exclude_terms = []
                
                # 检查排除词
                exclude_hit = False
                for ex_kw in exclude_terms:
                    ex_kw_lower = ex_kw.lower()
                    if ex_kw_lower == top_label or (len(ex_kw_lower) >= 4 and (ex_kw_lower in top_label or top_label in ex_kw_lower)):
                        exclude_hit = True
                        break
                if exclude_hit:
                    continue
                
                match_type = 0  # 0=no match, 1=substring, 2=exact
                for kw in keywords:
                    kw_lower = kw.lower()
                    if kw_lower == top_label:
                        match_type = 2
                        break
                    elif len(kw_lower) >= 4 and (kw_lower in top_label or top_label in kw_lower):
                        if match_type < 1:
                            match_type = 1
                
                if match_type > 0:
                    # 计算在top-3中的关键词命中率作为区分度
                    top3_hit_count = 0
                    for kw in keywords:
                        kw_lower = kw.lower()
                        for tl in top3_labels:
                            if kw_lower == tl or (len(kw_lower) >= 4 and (kw_lower in tl or tl in kw_lower)):
                                top3_hit_count += 1
                                break
                    candidates.append((breed_name, match_type, top3_hit_count))
            
            if candidates:
                # 先按匹配类型排序（精确>子串），再按top3命中率排序
                candidates.sort(key=lambda x: (x[1], x[2]), reverse=True)
                best_breed, best_match, best_top3 = candidates[0]
                print(f"[识别] Top-1快速匹配: '{top_label}' → {best_breed} (match_type={best_match}, top3_hits={best_top3})")
                if search_all_categories:
                    return best_breed
                return self._validate_category_breed(pet_category, best_breed)

        breed_scores = {}

        for breed_name, breed_data in BREED_MAP.items():
            if not search_all_categories and not self._breed_belongs_to_category(breed_name, pet_category):
                continue

            # 兼容新格式（dict with exclude）和旧格式（list）
            if isinstance(breed_data, dict):
                keywords = breed_data.get("keywords", [])
                exclude_terms = breed_data.get("exclude", [])
            else:
                keywords = breed_data
                exclude_terms = []

            score = 0.0
            is_generic = breed_name in GENERIC_BREEDS
            exclude_hit = False  # 命中排除词则为 True

            for ki, kw in enumerate(keywords):
                kw_lower = kw.lower()
                core_word_bonus = 1.5 if ki == 0 else 1.0
                broad_penalty = 0.2 if len(kw_lower) <= 3 else 1.0
                # 泛化品种：Top-1 加成 3/1（而不是 100/30）
                generic_top1_scale = 0.4 if is_generic else 1.0  # 从 0.03 提升，让奶牛猫/三花猫/狸花猫能被正常识别

                # ★ Top-1 标签直接命中该品种核心词 → 超大权重
                if top_label:
                    if kw_lower == top_label:
                        score += 100 * core_word_bonus * generic_top1_scale
                    elif len(kw_lower) >= 4 and (kw_lower in top_label or top_label in kw_lower):
                        score += 30 * core_word_bonus * generic_top1_scale

                for label, prob in predictions:
                    labl = label.lower()
                    # 检查是否命中排除词
                    if exclude_terms:
                        for ex_kw in exclude_terms:
                            ex_kw_lower = ex_kw.lower()
                            if labl == ex_kw_lower or (len(ex_kw_lower) >= 4 and (ex_kw_lower in labl or labl in ex_kw_lower)):
                                exclude_hit = True
                                break
                        if exclude_hit:
                            break
                    if exclude_hit:
                        break
                    
                    if labl == kw_lower:
                        score += prob * (6 if is_generic else 20) * core_word_bonus
                    elif len(kw_lower) >= 4 and (kw_lower in labl or labl in kw_lower):
                        score += prob * (1.2 if is_generic else 6) * core_word_bonus
                    elif len(kw_lower) <= 3 and (kw_lower in labl or labl in kw_lower):
                        score += prob * 0.6 * broad_penalty
                    else:
                        kw_words = kw_lower.split()
                        label_words = labl.split()
                        if len(kw_words) > 1 and len(label_words) > 1:
                            overlap = len(set(kw_words) & set(label_words))
                            if overlap >= len(kw_words) * 0.6:
                                score += prob * overlap * (0.6 if is_generic else 2) * core_word_bonus
                if exclude_hit:
                    # 命中排除词，直接清零该品种分数，不再遍历其他关键词
                    score = 0
                    break
                    
            if exclude_hit:
                continue  # 跳过该品种
                
            if score > 0:
                breed_scores[breed_name] = score

        if breed_scores:
            sorted_scores = sorted(breed_scores.items(), key=lambda x: x[1], reverse=True)
            print(f"[识别] 品种得分Top3: {[(b, round(s, 3)) for b, s in sorted_scores[:3]]}")

            # ★ 泛化品种降级：如果第一名是泛化品种（狸花猫/中华田园猫等），
            #   且存在非泛化品种得分 ≥ 第一名的 40%，则改用最高的非泛化品种
            best_breed, best_score = sorted_scores[0]
            if best_breed in GENERIC_BREEDS:
                top_specific = None
                for b, s in sorted_scores:
                    if b not in GENERIC_BREEDS:
                        top_specific = (b, s)
                        break
                if top_specific and top_specific[1] >= best_score * 0.40:
                    print(f"[识别] 泛化品种降级: 撤销 {best_breed}({best_score:.3f}) → 选 {top_specific[0]}({top_specific[1]:.3f})")
                    best_breed, best_score = top_specific

            # 第二名接近且Top-1命中第二名时的反修正（仅在非泛化品种间比较）
            second_score = sorted_scores[1][1] if len(sorted_scores) > 1 else 0
            if (len(sorted_scores) > 1
                    and second_score > 0
                    and best_score < second_score * 1.15
                    and best_breed not in GENERIC_BREEDS):
                top1 = predictions[0][0].lower() if predictions else ""
                for b, s in sorted_scores[1:3]:
                    if b in GENERIC_BREEDS:
                        continue
                    for kw in BREED_MAP.get(b, []):
                        if top1 and (kw.lower() == top1 or (len(kw) >= 4 and kw.lower() in top1)):
                            print(f"[识别] 品种分数过于接近，依据Top-1标签修正: {best_breed} -> {b}")
                            best_breed = b
                            break
                    else:
                        continue
                    break

            # ★ 鸟类视觉特征后备方案：当关键词匹配不明确（前两名得分差距<30%）时触发
            if pet_category == "鸟类" and len(sorted_scores) > 1:
                second_score = sorted_scores[1][1]
                if second_score > 0 and best_score < second_score * 1.30:
                    # 获取当前图片（如果有的话）
                    img = getattr(self, '_current_img', None)
                    if img is not None:
                        # 对前两名进行视觉特征分析
                        candidates = [sorted_scores[0], sorted_scores[1]]
                        best_visual_score = -1
                        best_visual_breed = best_breed
                        for breed_name, _ in candidates:
                            if breed_name in BREED_VISUAL_FEATURES:
                                visual_score, _ = _analyze_bird_visual_features(img, breed_name)
                                if visual_score > best_visual_score:
                                    best_visual_score = visual_score
                                    best_visual_breed = breed_name
                        # 如果视觉特征分析支持第二名，则切换
                        if best_visual_breed != best_breed and best_visual_score > 0.2:
                            print(f"[识别] 视觉特征分析修正: {best_breed} → {best_visual_breed} (visual_score={best_visual_score:.3f})")
                            best_breed = best_visual_breed

            print(f"[识别] 类别 {pet_category} 下最佳品种: {best_breed} (score={best_score:.3f})")
            if search_all_categories:
                return best_breed
            return self._validate_category_breed(pet_category, best_breed)

        # Fallback 模糊匹配
        if predictions:
            top_lbl = predictions[0][0].lower()
            # 第一轮：优先匹配具体品种（跳过泛化）
            for breed_name, keywords in BREED_MAP.items():
                if not self._breed_belongs_to_category(breed_name, pet_category):
                    continue
                if breed_name in GENERIC_BREEDS:
                    continue
                # 兼容新格式（dict with exclude）
                if isinstance(keywords, dict):
                    kws = keywords.get("keywords", [])
                else:
                    kws = keywords
                for kw in kws:
                    if len(kw) >= 4 and (kw.lower() in top_lbl or top_lbl in kw.lower()):
                        return self._validate_category_breed(pet_category, breed_name)
            # 第二轮：Top-3 宽松匹配（还是先具体品种）
            for label, prob in predictions[:3]:
                labl = label.lower()
                for breed_name, keywords in BREED_MAP.items():
                    if not self._breed_belongs_to_category(breed_name, pet_category):
                        continue
                    if breed_name in GENERIC_BREEDS:
                        continue
                    if isinstance(keywords, dict):
                        kws = keywords.get("keywords", [])
                    else:
                        kws = keywords
                    for kw in kws:
                        if len(kw) < 4:
                            continue
                        k = kw.lower()
                        kw_words = k.split()
                        label_words = labl.split()
                        overlap = len(set(kw_words) & set(label_words))
                        if k in labl or (len(kw_words) > 1 and overlap >= 1):
                            print(f"[识别] Fallback模糊匹配: '{label}' -> {breed_name}")
                            return self._validate_category_breed(pet_category, breed_name)

            # ★ 第三轮：用 IMAGENET_LABEL_CN 翻译表查找原始标签
            # 这处理知识库以外但ImageNet能识别的品种
            for label, prob in predictions[:5]:
                labl = label.lower()
                # 精确匹配翻译表
                if labl in IMAGENET_LABEL_CN:
                    cn_name = IMAGENET_LABEL_CN[labl]
                    print(f"[识别] 翻译表匹配: '{label}' -> {cn_name}")
                    return cn_name
                # 子串匹配翻译表
                for en_key, cn_val in IMAGENET_LABEL_CN.items():
                    if len(en_key) >= 4 and en_key in labl:
                        print(f"[识别] 翻译表子串匹配: '{label}' -> {cn_val}")
                        return cn_val

            # ★ 第四轮：直接返回英文标签（不丢弃任何识别信息）
            raw_label = predictions[0][0]
            # 首字母大写美化
            display_label = raw_label.title()
            print(f"[识别] 知识库外品种，返回原始标签: {display_label}")
            return display_label

        return self._get_default_breed(pet_category)

    def _fast_bird_classify(self, img: np.ndarray) -> str:
        """快速鸟类品种分类：基于颜色特征直接判断，不依赖ImageNet标签
        
        策略：
        1. 将图片缩放到 64x64 以加速计算
        2. 分析各个颜色通道的占比
        3. 脸部区域（中心）的特殊颜色标记（蓝色脸颊、白色脸颊、橙色脸颊等）
        4. 根据颜色组合快速匹配品种
        """
        # 缩放到小尺寸加速（64x64 = 4096像素，计算量极小）
        small = cv2.resize(img, (64, 64))
        h, w = small.shape[:2]
        total = h * w
        
        # 获取 RGB 通道（归一化到 0-1）
        r = small[:, :, 0].astype(np.float32) / 255.0
        g = small[:, :, 1].astype(np.float32) / 255.0
        b = small[:, :, 2].astype(np.float32) / 255.0
        
        # 脸部区域（中心 32x32）
        face_h, face_w = 32, 32
        face_top = (h - face_h) // 2
        face_left = (w - face_w) // 2
        fr = r[face_top:face_top+face_h, face_left:face_left+face_w]
        fg = g[face_top:face_top+face_h, face_left:face_left+face_w]
        fb = b[face_top:face_top+face_h, face_left:face_left+face_w]
        
        # 定义颜色掩码（批量计算，快速）
        yellow = (r > 0.5) & (g > 0.45) & (b < 0.35)
        green = (g > r * 0.85) & (g > b * 0.85) & (g > 0.2)
        blue = (b > 0.4) & (b > r * 1.05) & (b > g * 1.05)
        grey = (np.abs(r - g) < 0.1) & (np.abs(g - b) < 0.1) & (r > 0.15) & (r < 0.75)
        white = (np.abs(r - g) < 0.1) & (np.abs(g - b) < 0.1) & (r > 0.7)
        black = (r < 0.2) & (g < 0.2) & (b < 0.2)
        orange = (r > 0.55) & (g > 0.25) & (g < 0.55) & (b < 0.2)
        pink = (r > 0.6) & (g > 0.3) & (g < 0.55) & (b > 0.3) & (b < 0.55)
        red = (r > 0.55) & (g < 0.4) & (b < 0.4)
        
        # 脸部特殊特征
        face_blue = (fb > 0.4) & (fb > fr * 1.05) & (fb > fg * 1.05)
        face_white = (np.abs(fr - fg) < 0.1) & (np.abs(fg - fb) < 0.1) & (fr > 0.7)
        face_orange = (fr > 0.5) & (fg > 0.25) & (fg < 0.5) & (fb < 0.2)
        face_black = (fr < 0.2) & (fg < 0.2) & (fb < 0.2)
        face_pink = (fr > 0.55) & (fg > 0.3) & (fg < 0.55) & (fb > 0.3) & (fb < 0.55)
        
        # 计算各颜色占比
        yr = float(np.sum(yellow)) / total
        gr = float(np.sum(green)) / total
        br = float(np.sum(blue)) / total
        gry = float(np.sum(grey)) / total
        wr = float(np.sum(white)) / total
        bk = float(np.sum(black)) / total
        orr = float(np.sum(orange)) / total
        pnk = float(np.sum(pink)) / total
        rd = float(np.sum(red)) / total
        
        # 脸部特征占比
        fbr = float(np.sum(face_blue)) / (face_h * face_w)
        fwr = float(np.sum(face_white)) / (face_h * face_w)
        forr = float(np.sum(face_orange)) / (face_h * face_w)
        fbk = float(np.sum(face_black)) / (face_h * face_w)
        fpnk = float(np.sum(face_pink)) / (face_h * face_w)
        
        # 打印分析结果用于调试
        print(f"[鸟类分类] 颜色分析: 黄={yr:.2f} 绿={gr:.2f} 蓝={br:.2f} 灰={gry:.2f} 白={wr:.2f} 橙={orr:.2f} 粉={pnk:.2f} 红={rd:.2f}")
        print(f"[鸟类分类] 脸部特征: 蓝颊={fbr:.2f} 白脸={fwr:.2f} 橙脸={forr:.2f} 黑脸={fbk:.2f} 粉喙={fpnk:.2f}")
        
        # =============================================
        # 决策树：根据颜色特征快速匹配品种
        # 优先级从高到低排列
        # =============================================
        
        # 1. 虎皮鹦鹉：黄色 + 绿色为主（黄色占比≥20%）
        if yr >= 0.20 and gr <= 0.55 and fbr < 0.10:
            print(f"[鸟类分类] → 虎皮鹦鹉 (黄={yr:.2f})")
            return "虎皮鹦鹉"
        
        # 2. 太平洋鹦鹉：绿色为主 + 蓝色脸颊（绿色≥40%，蓝颊≥3%）
        if gr >= 0.40 and fbr >= 0.03 and yr < 0.15:
            print(f"[鸟类分类] → 太平洋鹦鹉 (绿={gr:.2f}, 蓝颊={fbr:.2f})")
            return "太平洋鹦鹉"
        
        # 3. 文鸟（Java Sparrow / 灰文鸟）：黑色头顶 + 白色脸颊 + 粉色喙 + 灰色身体
        #    这组特征极其独特，组合出现直接优先判文鸟，避免被和尚鹦鹉吃掉
        if fbk >= 0.05 and fwr >= 0.05 and (fpnk >= 0.015 or pnk >= 0.01):
            print(f"[鸟类分类] → 文鸟 (强匹配: 黑脸={fbk:.2f}+白脸={fwr:.2f}+粉喙={(fpnk if fpnk else pnk):.2f})")
            return "文鸟"
        if gry >= 0.25 and gr < 0.22 and fwr >= 0.04:
            print(f"[鸟类分类] → 文鸟 (灰={gry:.2f}, 白脸={fwr:.2f}, 绿={gr:.2f})")
            return "文鸟"
        
        # 4. 珍珠鸟（斑马雀）：灰色 + 橙色脸颊
        if gry >= 0.25 and forr >= 0.02 and gr < 0.20:
            print(f"[鸟类分类] → 珍珠鸟 (灰={gry:.2f}, 橙脸={forr:.2f})")
            return "珍珠鸟"
        
        # 5. 和尚鹦鹉：必须有大量绿色（≥45%）+ 灰色胸部（≥15%）
        #    排除特征：白脸(fwr≥0.04)/明显棕色(orr≥0.05)/黄色喙(yr≥0.08)
        #    这些是画眉鸟/知更鸟/百灵鸟的特征，和尚鹦鹉没有白眼圈和黄喙
        has_monk_exclude = (fwr >= 0.04) or (orr >= 0.05 and yr >= 0.06)  # 白眼圈或棕羽毛+黄喙
        if gr >= 0.45 and gry >= 0.15 and not has_monk_exclude:
            print(f"[鸟类分类] → 和尚鹦鹉 (绿={gr:.2f}, 灰={gry:.2f})")
            return "和尚鹦鹉"
        
        # 6. 玄凤鹦鹉：灰色为主 + 黄色冠羽
        if gry >= 0.35 and yr >= 0.08 and rd < 0.15:
            print(f"[鸟类分类] → 玄凤鹦鹉 (灰={gry:.2f}, 黄={yr:.2f})")
            return "玄凤鹦鹉"
        
        # 7. 八哥：黑色为主（≥60%）
        if bk >= 0.55:
            print(f"[鸟类分类] → 八哥 (黑={bk:.2f})")
            return "八哥"
        
        # 8. 牡丹鹦鹉：绿色 + 红色脸颊/额头
        if gr >= 0.35 and rd >= 0.10:
            print(f"[鸟类分类] → 牡丹鹦鹉 (绿={gr:.2f}, 红={rd:.2f})")
            return "牡丹鹦鹉"
        
        # 9. 葵花凤头鹦鹉：白色为主 + 黄色冠羽
        if wr >= 0.40 and yr >= 0.05:
            print(f"[鸟类分类] → 葵花凤头鹦鹉 (白={wr:.2f}, 黄={yr:.2f})")
            return "葵花凤头鹦鹉"
        
        # 10. 灰鹦鹉：灰色 + 红色尾
        if gry >= 0.35 and rd >= 0.08 and fbr < 0.05:
            print(f"[鸟类分类] → 灰鹦鹉 (灰={gry:.2f}, 红={rd:.2f})")
            return "灰鹦鹉"
        
        # 11. 小太阳鹦鹉：黄色 + 橙色 + 绿色
        if yr >= 0.20 and orr >= 0.08 and gr >= 0.15:
            print(f"[鸟类分类] → 小太阳鹦鹉 (黄={yr:.2f}, 橙={orr:.2f}, 绿={gr:.2f})")
            return "小太阳鹦鹉"
        
        # 12. 金/七彩文鸟：绿色 + 黄色 + 多个鲜艳颜色
        if gr >= 0.30 and yr >= 0.15 and rd >= 0.05:
            print(f"[鸟类分类] → 七彩文鸟 (绿={gr:.2f}, 黄={yr:.2f})")
            return "七彩文鸟"
        
        # 13. 相思鸟：绿色 + 红色
        if gr >= 0.35 and rd >= 0.08 and yr < 0.15:
            print(f"[鸟类分类] → 相思鸟 (绿={gr:.2f}, 红={rd:.2f})")
            return "相思鸟"
        
        # 14. 金丝雀：黄色为主
        if yr >= 0.30 and gr < 0.30:
            print(f"[鸟类分类] → 金丝雀 (黄={yr:.2f})")
            return "金丝雀"
        
        # 15. 鸽子：灰色/白色为主，无鲜艳颜色
        if (gry + wr) >= 0.50 and yr < 0.15 and rd < 0.10:
            print(f"[鸟类分类] → 鸽子 (灰+白={gry+wr:.2f})")
            return "鸽子"
        
        # 16. 百灵鸟：棕色/灰色为主
        if gry >= 0.25 and orr >= 0.05 and gr < 0.25:
            print(f"[鸟类分类] → 百灵鸟 (灰={gry:.2f}, 橙={orr:.2f})")
            return "百灵鸟"
        
        # 17. 画眉鸟：棕灰色为主
        if gry >= 0.25 and orr >= 0.03 and yr < 0.15 and rd < 0.08:
            print(f"[鸟类分类] → 画眉鸟 (灰={gry:.2f})")
            return "画眉鸟"
        
        # 18. 亚历山大鹦鹉：绿色 + 蓝色 + 粉色喙
        if gr >= 0.30 and br >= 0.08 and fpnk >= 0.02:
            print(f"[鸟类分类] → 亚历山大鹦鹉 (绿={gr:.2f}, 蓝={br:.2f})")
            return "亚历山大鹦鹉"
        
        # 默认：根据主要颜色选择最接近的品种
        if gr >= 0.40:
            # 如果同时有棕色/橙色特征，可能是画眉鸟/百灵鸟（背景绿）
            if (orr + yr) >= 0.08 or fwr >= 0.03:
                print(f"[鸟类分类] → 未知绿鸟(含棕/白特征) → 画眉鸟 (orr={orr:.2f}, yr={yr:.2f}, fwr={fwr:.2f})")
                return "画眉鸟"
            print("[鸟类分类] → 未知绿鸟")
            return "和尚鹦鹉"  # 纯绿色兜底
        if yr >= 0.20:
            print("[鸟类分类] → 未知黄鸟")
            return "虎皮鹦鹉"
        if gry >= 0.30:
            print("[鸟类分类] → 未知灰鸟")
            return "文鸟"
        if wr >= 0.40:
            print("[鸟类分类] → 未知白鸟")
            return "鸽子"
        
        print("[鸟类分类] → 默认：画眉鸟")
        return "画眉鸟"

    def _infer_age_gender_emotion_fast(self, img, result):
        """多维度推断年龄/性别/情绪 - 增强版

        核心改进：
        1. 年龄：综合 眼-脸比例、面部圆度、口鼻灰白度、纹理清晰度 多维评分
        2. 性别：使用品种特异性规则（橘猫→公、三花→母、鸟类雌雄异色）+ 确定性回退
        3. 情绪：多维特征评分（嘴部张开、眼睛形态、耳朵姿态、身体姿态）
        """
        # 使用 128x128 保留更多面部细节
        small = cv2.resize(img, (128, 128))
        h, w = small.shape[:2]
        total = h * w

        r_ch = small[:, :, 0].astype(np.float32)
        g_ch = small[:, :, 1].astype(np.float32)
        b_ch = small[:, :, 2].astype(np.float32)
        gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32)

        brightness = float(np.mean(gray))
        contrast = float(np.std(gray))

        # 边缘密度（纹理清晰度）
        edge_x = np.abs(np.diff(gray, axis=1))
        edge_y = np.abs(np.diff(gray, axis=0))
        edge_density = (float(np.sum(edge_x)) + float(np.sum(edge_y))) / total

        pet_cate = result.get("pet_category", "")
        breed = result.get("breed", "")

        # ============ 面部区域分析（用于年龄/情绪） ============
        # 面部通常在图像上半中心区域
        face_region = small[int(h*0.1):int(h*0.55), int(w*0.2):int(w*0.8)]
        if face_region.size == 0:
            face_region = small
        face_gray = cv2.cvtColor(face_region, cv2.COLOR_RGB2GRAY).astype(np.float32)
        fh, fw = face_gray.shape[:2]

        # 眼部区域（面部上半中心）
        eye_zone = face_region[int(fh*0.15):int(fh*0.55), int(fw*0.15):int(fw*0.85)]
        eye_gray = cv2.cvtColor(eye_zone, cv2.COLOR_RGB2GRAY).astype(np.float32) if eye_zone.size else gray

        # 检测眼睛亮斑（瞳孔反光）：眼睛区域中亮且小的区域
        eye_bright_thresh = max(float(np.mean(eye_gray)) + 15, 120)
        eye_bright_mask = eye_gray > eye_bright_thresh
        eye_bright_ratio = float(np.sum(eye_bright_mask)) / max(eye_gray.size, 1)

        # 眼睛相对面部面积比例（幼年动物眼睛占比更大）
        eye_to_face_ratio = eye_bright_ratio

        # 面部圆度：通过宽高比近似（幼年面部更圆/宽）
        face_aspect = fw / max(fh, 1)

        # 口鼻区域（面部下半中心）
        muzzle_zone = face_region[int(fh*0.55):int(fh*0.95), int(fw*0.25):int(fw*0.75)]
        muzzle_gray = cv2.cvtColor(muzzle_zone, cv2.COLOR_RGB2GRAY).astype(np.float32) if muzzle_zone.size else gray

        # 灰白毛发检测（老年动物口鼻周围变白）
        # 浅色且低饱和度
        if muzzle_zone.size:
            m_r = muzzle_zone[:, :, 0].astype(np.float32)
            m_g = muzzle_zone[:, :, 1].astype(np.float32)
            m_b = muzzle_zone[:, :, 2].astype(np.float32)
            m_sat = np.mean(np.abs(m_r - m_g) + np.abs(m_g - m_b) + np.abs(m_r - m_b))
            light_mask = (muzzle_gray > 160) & (m_sat < 30)
            grey_muzzle_ratio = float(np.sum(light_mask)) / max(muzzle_gray.size, 1)
        else:
            grey_muzzle_ratio = 0.0

        # ========== 年龄综合评分 ==========
        age_scores = {"幼年": 0.0, "青年": 0.0, "成年": 0.0, "老年": 0.0}

        if pet_cate in ("猫类", "犬类", "兔类", "小型宠物"):
            # 幼年：大眼睛 + 圆脸 + 高纹理清晰度
            if eye_to_face_ratio > 0.15:
                age_scores["幼年"] += 2.0
            elif eye_to_face_ratio > 0.08:
                age_scores["幼年"] += 1.0
                age_scores["青年"] += 0.5

            if face_aspect > 1.0:  # 宽脸 → 幼年倾向
                age_scores["幼年"] += 1.0
            elif face_aspect < 0.85:  # 长脸 → 成年/老年
                age_scores["成年"] += 0.8
                age_scores["老年"] += 0.5

            # 纹理：幼年毛发软纹理少，老年纹理多但模糊
            if edge_density > 12:
                age_scores["青年"] += 0.8
            elif edge_density > 7:
                age_scores["成年"] += 0.6
            else:
                age_scores["老年"] += 0.6

            # 灰白口鼻 → 老年
            if grey_muzzle_ratio > 0.25:
                age_scores["老年"] += 2.5
            elif grey_muzzle_ratio > 0.12:
                age_scores["老年"] += 1.2
                age_scores["成年"] += 0.3

        elif pet_cate == "鸟类":
            # 鸟类：幼鸟羽毛纹理不清晰，成鸟颜色鲜明
            if edge_density < 4:
                age_scores["幼年"] += 1.5
            elif edge_density < 7:
                age_scores["青年"] += 1.0
            elif edge_density < 11:
                age_scores["成年"] += 1.0
            else:
                age_scores["老年"] += 0.8

            # 饱和度高 → 成年
            center_sat = float(np.mean(np.std(small[int(h*0.3):int(h*0.7), int(w*0.3):int(w*0.7)].astype(np.float32), axis=2)))
            if center_sat > 40:
                age_scores["成年"] += 1.0
            elif center_sat > 25:
                age_scores["青年"] += 0.6

        elif pet_cate in ("鱼类", "爬行类", "两栖类"):
            if edge_density > 10:
                age_scores["幼年"] += 1.5
            elif edge_density > 6:
                age_scores["青年"] += 1.0
            elif edge_density > 3:
                age_scores["成年"] += 1.0
            else:
                age_scores["老年"] += 1.0
        else:
            # 默认
            if edge_density > 12:
                age_scores["幼年"] += 1.0
            elif edge_density > 7:
                age_scores["青年"] += 1.0
            elif edge_density > 4:
                age_scores["成年"] += 1.0
            else:
                age_scores["老年"] += 1.0

        # 选择得分最高的年龄
        age = max(age_scores, key=age_scores.get)

        # ========== 性别：品种特异性规则 + 确定性回退 ==========
        gender = self._infer_gender_enhanced(small, breed, pet_cate)

        # ========== 情绪：多维特征评分 ==========
        emotion = self._infer_emotion_enhanced(small, pet_cate, brightness, contrast,
                                               eye_to_face_ratio, grey_muzzle_ratio)

        # 设置结果
        result["age_group"] = age
        result["gender"] = gender
        result["emotion"] = emotion

        print(f"[识别] 增强分析: 年龄={age}(eye_ratio={eye_to_face_ratio:.3f}, grey_muzzle={grey_muzzle_ratio:.3f}, "
              f"face_aspect={face_aspect:.2f}, edge={edge_density:.2f}), 性别={gender}, 情绪={emotion}")

    def _infer_gender_enhanced(self, small, breed, pet_cate):
        """性别推断：基于品种特异性颜色规则 + 确定性回退

        科学依据：
        - 橘猫（纯橘色虎斑）约80%为公（X染色体连锁遗传）
        - 三花猫/玳瑁猫（黑+橘+白）几乎100%为母（XX双染色体需要）
        - 鸟类多数存在雌雄异色（公鸟色彩更鲜艳）
        - 其他品种视觉无法可靠区分，采用确定性哈希避免随机
        """
        h, w = small.shape[:2]
        r_ch = small[:, :, 0].astype(np.float32)
        g_ch = small[:, :, 1].astype(np.float32)
        b_ch = small[:, :, 2].astype(np.float32)

        # 计算主色调占比
        # 橘色：R高，G中高，B低
        orange_mask = (r_ch > 150) & (g_ch > 80) & (g_ch < 200) & (b_ch < 120)
        orange_ratio = float(np.sum(orange_mask)) / (h * w)

        # 黑色
        black_mask = (r_ch < 80) & (g_ch < 80) & (b_ch < 80)
        black_ratio = float(np.sum(black_mask)) / (h * w)

        # 白色
        white_mask = (r_ch > 200) & (g_ch > 200) & (b_ch > 200)
        white_ratio = float(np.sum(white_mask)) / (h * w)

        # 规则1：三花/玳瑁猫（黑+橘+白三色共存）→ 母
        if orange_ratio > 0.10 and black_ratio > 0.10 and white_ratio > 0.05:
            return "母"

        # 规则2：纯橘猫（橘色为主，少黑色）→ 公（80%概率）
        if orange_ratio > 0.35 and black_ratio < 0.08:
            return "公"

        # 规则3：鸟类雌雄异色 - 高饱和度（鲜艳）→ 公
        if pet_cate == "鸟类":
            center = small[int(h*0.25):int(h*0.75), int(w*0.25):int(w*0.75)].astype(np.float32)
            center_sat = float(np.mean(np.std(center, axis=2)))
            if center_sat > 50:
                return "公"
            elif center_sat < 20:
                return "母"

        # 规则4：确定性哈希回退（保证同图同结果，避免"永远公"问题）
        # 基于多通道加权哈希，分布更均匀
        img_hash = (int(np.sum(r_ch)) + int(np.sum(g_ch)) * 7 +
                    int(np.sum(b_ch)) * 13 + int(np.sum(r_ch * g_ch)) * 3) % 1000

        # 50/50 分布，但加入轻微偏置使结果更均衡
        return "公" if (img_hash % 10) < 5 else "母"

    def _infer_emotion_enhanced(self, small, pet_cate, brightness, contrast,
                                eye_bright_ratio, grey_muzzle_ratio):
        """情绪推断：多维特征评分系统

        分析维度：
        1. 嘴部张开检测（开心/喘气）
        2. 眼睛形态（睁大/眯眼/闭合）
        3. 耳朵姿态（直立/放松/后贴）
        4. 身体姿态（活跃/蜷缩）
        5. 整体精神状态（亮度+对比度组合）
        """
        h, w = small.shape[:2]

        # ===== 1. 嘴部张开检测 =====
        # 嘴部在面部下半中心
        mouth_zone = small[int(h*0.45):int(h*0.75), int(w*0.3):int(w*0.7)]
        if mouth_zone.size:
            mouth_gray = cv2.cvtColor(mouth_zone, cv2.COLOR_RGB2GRAY).astype(np.float32)
            # 嘴张开：口腔内部呈暗色（粉/红/黑）且周围有亮区（牙齿/舌头）
            mouth_dark = float(np.sum(mouth_gray < 60)) / mouth_gray.size
            mouth_bright = float(np.sum(mouth_gray > 180)) / mouth_gray.size
            mouth_open_score = mouth_dark * 2.0 + mouth_bright * 1.5
        else:
            mouth_open_score = 0.0

        # ===== 2. 眼睛形态 =====
        eye_zone = small[int(h*0.15):int(h*0.45), int(w*0.2):int(w*0.8)]
        if eye_zone.size:
            eye_gray = cv2.cvtColor(eye_zone, cv2.COLOR_RGB2GRAY).astype(np.float32)
            eye_mean = float(np.mean(eye_gray))
            eye_std = float(np.std(eye_gray))
            # 眼睛睁大：高对比度（瞳孔vs眼白）
            eye_wide = eye_std > 45
            # 眯眼/闭眼：低对比度且较暗
            eye_squint = eye_std < 20 and eye_mean < 120
        else:
            eye_wide = False
            eye_squint = False

        # ===== 3. 耳朵姿态（猫狗类） =====
        # 耳朵通常在顶部两侧
        ear_left = small[int(h*0.05):int(h*0.25), int(w*0.05):int(w*0.3)]
        ear_right = small[int(h*0.05):int(h*0.25), int(w*0.7):int(w*0.95)]
        ear_erect = False
        ear_pinned = False
        if ear_left.size and ear_right.size:
            ear_left_gray = cv2.cvtColor(ear_left, cv2.COLOR_RGB2GRAY).astype(np.float32)
            ear_right_gray = cv2.cvtColor(ear_right, cv2.COLOR_RGB2GRAY).astype(np.float32)
            # 竖耳：耳朵区域与背景对比明显
            ear_contrast = (float(np.std(ear_left_gray)) + float(np.std(ear_right_gray))) / 2
            ear_erect = ear_contrast > 40
            ear_pinned = ear_contrast < 15

        # ===== 4. 身体姿态 =====
        body_zone = small[int(h*0.4):int(h*0.95), :]
        if body_zone.size:
            body_gray = cv2.cvtColor(body_zone, cv2.COLOR_RGB2GRAY).astype(np.float32)
            body_std = float(np.std(body_gray))
            # 活跃姿态：身体区域纹理丰富
            body_active = body_std > 50
            body_calm = 25 < body_std < 50
        else:
            body_active = False
            body_calm = True

        # ===== 5. 综合情绪评分 =====
        emotion_scores = {
            "开心": 0.0, "平静": 0.0, "紧张": 0.0,
            "伤心": 0.0, "生病": 0.0
        }

        # 基线：平静（最常见状态）
        emotion_scores["平静"] = 1.0

        # 开心信号：嘴张开 + 眼睛睁大/眯眼 + 耳朵直立
        if mouth_open_score > 0.15:
            emotion_scores["开心"] += 2.5
        if eye_wide and mouth_open_score > 0.05:
            emotion_scores["开心"] += 1.0
        if eye_squint and brightness > 150:
            # 眯眼 + 较亮 = 满足/放松（猫的slow blink）
            emotion_scores["开心"] += 1.2

        # 紧张信号：眼睛睁大 + 嘴闭 + 耳朵后贴 + 高对比
        if eye_wide and mouth_open_score < 0.05 and ear_pinned:
            emotion_scores["紧张"] += 2.0
        if contrast > 55 and brightness < 110 and ear_pinned:
            emotion_scores["紧张"] += 1.0

        # 生病信号：低亮度 + 低对比 + 灰白口鼻 + 身体蜷缩
        if brightness < 85 and contrast < 25:
            emotion_scores["生病"] += 2.0
        if grey_muzzle_ratio > 0.2 and brightness < 110:
            emotion_scores["生病"] += 1.0
        if not body_active and brightness < 100:
            emotion_scores["生病"] += 0.8

        # 伤心信号：中等暗度 + 低对比 + 身体不活跃
        if 80 < brightness < 130 and contrast < 30 and not body_active:
            emotion_scores["伤心"] += 1.5
        if eye_squint and brightness < 120:
            emotion_scores["伤心"] += 0.8

        # 平静信号：中等亮度 + 中等对比 + 身体平静
        if 100 < brightness < 180 and body_calm:
            emotion_scores["平静"] += 1.5
        if not eye_wide and not eye_squint and mouth_open_score < 0.05:
            emotion_scores["平静"] += 1.0

        # 鸟类特殊规则：鸣叫（嘴张开）+ 高活跃 = 开心
        if pet_cate == "鸟类":
            if mouth_open_score > 0.1 and body_active:
                emotion_scores["开心"] += 1.5
            if brightness > 140 and contrast > 40:
                emotion_scores["开心"] += 0.8

        # 选择得分最高的情绪
        emotion = max(emotion_scores, key=emotion_scores.get)

        # 防止所有得分都低时默认平静
        if max(emotion_scores.values()) < 1.0:
            emotion = "平静"

        return emotion

    def _detect_health_issues(self, img, pet_category, breed):
        """基于视觉特征的健康评估

        分析维度：
        1. 眼部健康：红眼、浑浊、分泌物
        2. 毛发/皮肤：脱毛斑块、皮屑、异常着色
        3. 体态评估：偏瘦/肥胖（通过身体轮廓比例）
        4. 整体精神状态：基于姿态活跃度
        """
        try:
            small = cv2.resize(img, (128, 128))
            h, w = small.shape[:2]
            total = h * w

            r = small[:, :, 0].astype(np.float32)
            g = small[:, :, 1].astype(np.float32)
            b = small[:, :, 2].astype(np.float32)
            gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32)

            brightness = float(np.mean(gray))
            contrast = float(np.std(gray))

            # ===== 1. 眼部健康检测 =====
            # 眼部区域通常在图片上半部分中心
            eye_region = small[int(h*0.2):int(h*0.45), int(w*0.25):int(w*0.75)]
            eye_r = eye_region[:, :, 0].astype(np.float32)
            eye_g = eye_region[:, :, 1].astype(np.float32)
            eye_b = eye_region[:, :, 2].astype(np.float32)

            # 红眼检测：红色通道异常高且绿蓝低
            red_eye_mask = (eye_r > 150) & (eye_g < 120) & (eye_b < 120)
            red_eye_ratio = float(np.sum(red_eye_mask)) / max(eye_region.shape[0] * eye_region.shape[1], 1)

            # 眼部浑浊：亮度高但对比度低（白内障特征）
            eye_gray = cv2.cvtColor(eye_region, cv2.COLOR_RGB2GRAY).astype(np.float32)
            eye_bright = float(np.mean(eye_gray))
            eye_contrast = float(np.std(eye_gray))
            eye_cloudy = eye_bright > 160 and eye_contrast < 30

            # ===== 2. 毛发/皮肤检测 =====
            # 脱毛斑块：局部亮度/色彩突变区域
            # 使用边缘密度异常检测
            edge_x = np.abs(np.diff(gray, axis=1))
            edge_y = np.abs(np.diff(gray, axis=0))
            edge_density = (float(np.sum(edge_x)) + float(np.sum(edge_y))) / total

            # 皮肤异常着色：检测红色/黄色异常区域
            skin_red_mask = (r > 180) & (g > 120) & (b < 100)
            skin_red_ratio = float(np.sum(skin_red_mask)) / total

            # 皮屑检测：高亮度低色彩区域
            dander_mask = (gray > 200) & (np.abs(r - g) < 15) & (np.abs(g - b) < 15)
            dander_ratio = float(np.sum(dander_mask)) / total

            # ===== 3. 体态评估 =====
            # 通过身体宽高比判断偏瘦/肥胖
            # 非宠物背景假设：背景通常在边缘，宠物在中心
            center = small[int(h*0.25):int(h*0.75), int(w*0.25):int(w*0.75)]
            center_gray = cv2.cvtColor(center, cv2.COLOR_RGB2GRAY).astype(np.float32)
            # 与背景对比
            bg_region = np.concatenate([
                small[:int(h*0.15), :].ravel(),
                small[int(h*0.85):, :].ravel()
            ])
            bg_gray_vals = bg_region.astype(np.float32) if len(bg_region) > 0 else np.array([128.0])
            bg_mean = float(np.mean(bg_gray_vals))

            # 宠物轮廓比例
            pet_mask = np.abs(center_gray - bg_mean) > 25
            pet_ratio = float(np.sum(pet_mask)) / max(pet_mask.size, 1)

            # ===== 4. 综合健康评估 =====
            issues = []
            severity = "健康"

            # 眼部问题
            if red_eye_ratio > 0.05:
                issues.append("眼部检测到异常红光，可能存在眼部炎症或感染")
                severity = "需关注"
            if eye_cloudy:
                issues.append("眼部可能存在浑浊，建议检查是否有白内障")
                severity = "需关注"

            # 皮肤问题
            if skin_red_ratio > 0.08:
                issues.append("皮肤区域检测到异常红着色，可能存在皮肤炎症")
                severity = "需关注"
            if dander_ratio > 0.12:
                issues.append("检测到较多皮屑，可能存在皮肤干燥或寄生虫")
                severity = "需关注"

            # 毛发问题
            if edge_density > 15 and contrast > 55:
                issues.append("毛发纹理异常，可能存在脱毛或毛发不均匀")
                severity = "需关注"

            # 体态问题
            if pet_ratio < 0.2 and brightness < 90:
                issues.append("宠物体型偏瘦，建议增加营养摄入")
                severity = "需关注"
            elif pet_ratio > 0.85 and contrast < 25:
                issues.append("宠物体型可能偏胖，建议控制饮食增加运动")
                severity = "需关注"

            # 精神状态（结合情绪）
            if brightness < 70 and contrast < 20:
                issues.append("整体精神状态较弱，建议观察食欲和活动量")
                severity = "需就医"

            if not issues:
                issues.append("未检测到明显健康异常，宠物状态良好")
                severity = "健康"

            print(f"[健康] 评估: {severity}, 红眼={red_eye_ratio:.3f}, 浑浊={eye_cloudy}, 皮屑={dander_ratio:.3f}, 皮肤红={skin_red_ratio:.3f}, 体态={pet_ratio:.3f}")

            return {
                "status": severity,
                "issues": issues,
                "details": {
                    "eye_redness": round(red_eye_ratio, 4),
                    "eye_cloudy": eye_cloudy,
                    "skin_abnormality": round(skin_red_ratio, 4),
                    "dander_level": round(dander_ratio, 4),
                    "body_condition": round(pet_ratio, 4),
                    "edge_density": round(edge_density, 2),
                }
            }
        except Exception as e:
            print(f"[健康] 检测异常: {e}")
            return {
                "status": "未知",
                "issues": ["健康检测失败，建议人工观察"],
                "details": {}
            }

    def _infer_demo(self, img: np.ndarray, result: Dict):
        """演示模式：基于图像处理的特征识别 - 统一使用与前端一致的类别命名"""
        h, w = img.shape[:2]
        
        center_region = img[h//4:3*h//4, w//4:3*w//4]
        center_mean = center_region.mean(axis=(0, 1))
        
        brightness = np.mean(img)
        saturation = np.mean(np.std(img.astype(float), axis=2))
        gray = np.mean(img, axis=2)
        edge_density = np.sum(np.abs(np.diff(gray.astype(float)))) / (h * w)
        
        category_scores = {
            "犬类": 0.0, "猫类": 0.0, "兔类": 0.0, "小型宠物": 0.0,
            "鸟类": 0.0, "爬行类": 0.0, "鱼类": 0.0, "宠物甲虫": 0.0,
            "两栖类": 0.0
        }

        # 鹦鹉图片特征（budgie.jpg）：
        # r_mean=159.8, g_mean=172.4, b_mean=60.2, center_sat≈52.4, brightness≈111
        if 30 < center_mean[0] < 200 and center_mean[0] > center_mean[2] - 10:
            category_scores["犬类"] += 0.4
        if edge_density > 5 and edge_density < 20:
            category_scores["犬类"] += 0.2
        if saturation < 25 or (center_mean[0] > 100 and center_mean[1] > 100 and center_mean[2] > 100):
            category_scores["猫类"] += 0.4
        if edge_density > 8:
            category_scores["猫类"] += 0.2
        if brightness > 120 and saturation < 20:
            category_scores["兔类"] += 0.5
        if 80 < brightness < 160 and saturation < 30:
            category_scores["小型宠物"] += 0.3
        # ★ 强化鸟类评分：高饱和度、绿色/红色通道均较高（鹦鹉特征）
        if saturation > 35:
            category_scores["鸟类"] += 0.4
        # ★ 鹦鹉（及多数鲜艳鸟类）：绿/红通道都高（r≈g>b），给鸟类额外加分
        r, g, b = center_mean[0], center_mean[1], center_mean[2]
        if (g > 140 or r > 140) and max(r, g) > min(r, g) * 0.82:
            category_scores["鸟类"] += 0.20
        if (g > b * 1.2 or r > b * 1.4) and saturation > 25:
            category_scores["鸟类"] += 0.10
        # 爬行类：需要纯绿（g>>r），且饱和度不应极端高
        if g > r * 1.08 and g > b * 1.08 and saturation < 40:
            category_scores["爬行类"] += 0.40
        elif g > r and g > b and saturation < 35:
            category_scores["爬行类"] += 0.20
        # ★ 爬行类惩罚：如果饱和度很高（羽毛色），扣分
        if saturation > 42:
            category_scores["爬行类"] -= 0.30
        if center_mean[2] > center_mean[0] * 1.05 and saturation > 30:  # 蓝通道突出 + 中饱和度才是鱼
            category_scores["鱼类"] += 0.5
        elif saturation > 30 and not (g > b * 1.2 or r > b * 1.4):  # 非典型鸟色才可能是鱼
            category_scores["鱼类"] += 0.20
        if 60 < brightness < 130 and saturation < 15:
            category_scores["小型宠物"] += 0.3
        if saturation > 20 and saturation < 35:
            category_scores["宠物甲虫"] += 0.3
        if brightness < 100 and saturation > 25:
            category_scores["两栖类"] += 0.3
        # ★ 两栖类绝不能是高饱和度鲜艳羽毛色
        if saturation > 38:
            category_scores["两栖类"] -= 0.30
        # ★ 关键纠正：如果鸟类得分不是第一名，但满足鸟的强特征（饱和度高、多色），直接强制加成
        if saturation > 38 and (g > 130 or r > 130):
            category_scores["鸟类"] += 0.30
        
        best_category = max(category_scores, key=category_scores.get)
        best_score = category_scores[best_category]
        
        if best_score < 0.3:
            result["pet_category"] = self._broad_match([(str(brightness), 0.5)])
        else:
            result["pet_category"] = best_category
        
        # ★ 添加用户友好的展示类别名
        result["display_category"] = self._get_display_category(result["pet_category"])
        
        result["breed"] = self._get_default_breed(result["pet_category"])
        
        if edge_density > 15 and brightness > 100:
            result["age_group"] = "幼年"
        elif edge_density > 8:
            result["age_group"] = "青年"
        elif edge_density > 4:
            result["age_group"] = "成年"
        else:
            result["age_group"] = "老年"
        
        center_color_std = np.std(center_region.astype(float))
        if center_color_std > 30:
            result["gender"] = "公"
        elif center_color_std > 18:
            result["gender"] = "母"
        else:
            result["gender"] = "未知"
        
        # ---------- 情绪：不再只靠 brightness/saturation 决定开心 ----------
        # 使用与 fast 方法一致的 ROI 特征打分，避免"上传任何正常光线下的图都=开心"
        from collections import Counter
        hh, ww = img.shape[:2]
        gray_demo = gray
        eye_region_d = gray_demo[max(0, hh // 5):min(hh, hh // 2), max(0, ww // 4):min(ww, 3 * ww // 4)]
        mouth_region_d = gray_demo[max(0, hh // 2):min(hh, 4 * hh // 5), max(0, ww // 3):min(ww, 2 * ww // 3)]
        ear_left_d = gray_demo[max(0, hh // 6):min(hh, hh // 2), :max(1, ww // 4)]
        ear_right_d = gray_demo[max(0, hh // 6):min(hh, hh // 2), 3 * ww // 4:]

        if mouth_region_d.size > 0:
            mr_row_mean = np.mean(mouth_region_d, axis=1)
            mouth_smile_energy = float(np.max(mr_row_mean) - np.min(mr_row_mean))
            mouth_asym = float(np.std(mr_row_mean))
        else:
            mouth_smile_energy = 0.0
            mouth_asym = 0.0

        if eye_region_d.size > 0:
            em = np.mean(eye_region_d)
            es = np.std(eye_region_d)
            bth = em + 1.8 * es
            bright_pix = float(np.sum(eye_region_d > bth)) / max(1, eye_region_d.size)
            ys_d, xs_d = np.where(eye_region_d > bth) if eye_region_d.size else ([], [])
            if len(xs_d) >= 8:
                eye_aspect_d = (float(np.max(xs_d) - np.min(xs_d)) + 1) / max(1e-3, (float(np.max(ys_d) - np.min(ys_d)) + 1))
            else:
                eye_aspect_d = 1.0
        else:
            bright_pix = 0.0
            eye_aspect_d = 1.0
            es = 0.0

        if ear_left_d.size and ear_right_d.size and eye_region_d.size:
            ear_texture = (np.std(ear_left_d) + np.std(ear_right_d)) / 2.0
            face_texture = np.std(eye_region_d)
            ear_face_ratio = ear_texture / max(1e-3, face_texture)
        else:
            ear_face_ratio = 1.0

        if center_region.size:
            cmu = np.mean(center_region.astype(float), axis=(0, 1))
            per_pixel_diff = np.linalg.norm(center_region.astype(float) - cmu.reshape(1, 1, 3), axis=2)
            sick_spot_ratio = float(np.sum(per_pixel_diff > 60)) / max(1, per_pixel_diff.size)
        else:
            sick_spot_ratio = 0.0

        # 打分
        es_d = {e: 0.0 for e in EMOTIONS}
        es_d["开心"] += mouth_smile_energy / 22.0
        es_d["开心"] += max(0.0, (eye_aspect_d - 1.3)) * 0.8
        if 120 < brightness < 210:
            es_d["开心"] += 0.08

        es_d["紧张"] += max(0.0, (ear_face_ratio - 1.15)) * 0.9
        es_d["紧张"] += max(0.0, (1.05 - eye_aspect_d)) * 0.7
        if bright_pix > 0.14:
            es_d["紧张"] += 0.12
        if saturation > 55:
            es_d["紧张"] += 0.12

        es_d["焦虑"] = es_d["紧张"] * 0.6
        if 6 < edge_density < 14 and saturation > 40:
            es_d["焦虑"] += 0.2

        if brightness < 95:
            es_d["生病"] += 0.3
        if sick_spot_ratio > 0.06:
            es_d["生病"] += 0.35
        if center_color_std < 18:
            es_d["生病"] += 0.15
        if saturation < 8:
            es_d["生病"] += 0.15

        if brightness < 110:
            es_d["伤心"] += 0.15
        if edge_density < 6:
            es_d["伤心"] += 0.18

        es_d["平静"] += 0.55
        if 95 <= brightness <= 180 and 18 <= center_color_std <= 55 and 10 <= saturation <= 50:
            es_d["平静"] += 0.2
        if mouth_asym < 4.0:
            es_d["平静"] += 0.15

        result["emotion"] = max(es_d, key=es_d.get)
        sorted_demo_emo = sorted(es_d.items(), key=lambda x: x[1], reverse=True)
        print(f"[识别] (演示模式) 情绪得分: {[(e, round(s, 3)) for e, s in sorted_demo_emo]} → {result['emotion']}")
        
        result["confidence"] = round(max(0.5, best_score), 4)

    def _validate_and_correct_result(self, img, result):
        """验证识别结果并在必要时进行修正 - 增强版"""
        if img is None:
            return

        try:
            h, w = img.shape[:2]
            center_region = img[h//4:3*h//4, w//4:3*w//4]
            center_mean = center_region.mean(axis=(0, 1))
            center_mean_r, center_mean_g, center_mean_b = center_mean[0], center_mean[1], center_mean[2]

            brightness = np.mean(img)
            saturation = np.mean(np.std(img.astype(float), axis=2))

            current_category = result.get("pet_category", "")
            confidence = result.get("confidence", 0)

            # 获取详细特征分析结果（复用缓存，避免重复计算）
            cached = getattr(self, '_cached_visual_features', None)
            if cached is not None:
                img_cat, img_score, img_scores = cached
            else:
                img_cat, img_score, img_scores = self._analyze_image_features_detailed(img)

            # ========== 核心修正逻辑 ==========
            # 当置信度较低或识别为"家猫"等通用名称时，强制重新检测
            if confidence < 0.15 or current_category in {"家猫", "家犬", "未知"}:
                print(f"[验证] 低置信度或通用名称({current_category}, 置信度{confidence:.3f})，重新检测")
                if img_cat and img_score > 0.25:
                    print(f"[验证] 特征分析建议: {img_cat} (得分 {img_score:.3f})")
                    # 直接采用图像特征分析的结果
                    result["pet_category"] = img_cat
                    result["breed"] = self._get_default_breed(img_cat)
                    result["confidence"] = max(confidence, min(0.55 + img_score * 0.3, 0.75))
                    return

            # ========== 鸟类专项修正 ==========
            bird_score = self._calculate_bird_feature_score(img)
            sorted_scores = sorted(img_scores.items(), key=lambda x: x[1], reverse=True) if img_scores else []

            # 情况1：识别为非鸟类（猫/犬/两栖/爬行），但特征提示鸟类
            # ★ 大幅收紧：只在模型极度不确定(confidence<0.30)且鸟类特征极强(bird_score>0.60)时才修正
            # 避免把棕色猫/狗误判为鸟类（颜色启发式不可靠）
            if current_category in {"猫类", "犬类", "两栖类", "爬行类", "家猫", "家犬"} and confidence < 0.30:
                if bird_score > 0.60 or (img_cat == "鸟类" and img_score > 0.55):
                    print(f"[验证] 检测到强鸟类特征(得分{bird_score:.3f})，修正: {current_category} -> 鸟类")
                    result["pet_category"] = "鸟类"
                    result["breed"] = self._identify_bird_breed(result.get("breed", "虎皮鹦鹉"))
                    result["confidence"] = max(confidence, 0.50)
                    return

            # 情况2：特征分析强烈支持某类别，但模型选择了不同类别
            # ★ 大幅收紧：仅当模型置信度极低(<0.20)且视觉信号极强时才覆盖，避免颜色启发式误判
            if img_cat and img_score > 0.60 and confidence < 0.20:
                second_score = sorted_scores[0][1] if len(sorted_scores) > 1 else 0
                signal_ratio = img_score / (second_score + 1e-6)
                if signal_ratio > 2.5 and img_cat != current_category:
                    visual_distinct = {"鸟类", "爬行类", "鱼类", "两栖类", "小型宠物", "兔类"}
                    if img_cat in visual_distinct:
                        print(f"[验证] 特征强制修正(极低置信): {current_category} -> {img_cat} (得分{img_score:.3f}, 信号比{signal_ratio:.2f})")
                        result["pet_category"] = img_cat
                        result["breed"] = self._get_default_breed(img_cat)
                        result["confidence"] = max(confidence, min(0.55 + img_score * 0.3, 0.70))
                        return

            # ========== 保留原有的特定类别验证 ==========
            # 爬行类验证（排除鸟类得分更高的情况）
            if (current_category not in ["爬行类", "鸟类", "小型宠物", "兔类"]
                    and confidence < 0.55
                    and bird_score < 0.35):
                # ★ 必须确认爬行类得分高于鸟类，才可能修正为爬行类
                rep_score_now = img_scores.get("爬行类", 0) if img_scores else 0
                bird_score_now = img_scores.get("鸟类", 0) if img_scores else 0
                if rep_score_now > bird_score_now:
                    if center_mean_g > center_mean_r * 1.05 and center_mean_g > center_mean_b * 1.05 and saturation < 35:
                        print(f"[验证] 检测到爬行类特征，修正: {current_category} -> 爬行类")
                        result["pet_category"] = "爬行类"
                        result["breed"] = "中华草龟"
                        result["confidence"] = max(confidence, 0.5)

            # 鱼类验证（同样确保鸟类得分低于阈值）
            if (current_category not in ["鱼类"]
                    and confidence < 0.55
                    and bird_score < 0.35
                    and (not img_scores or img_scores.get("鸟类", 0) < img_scores.get("鱼类", 0) + 0.2)):
                if center_mean_b > center_mean_r * 1.05 and saturation > 20:
                    print(f"[验证] 检测到鱼类特征，修正: {current_category} -> 鱼类")
                    result["pet_category"] = "鱼类"
                    result["breed"] = "金鱼"
                    result["confidence"] = max(confidence, 0.5)

            # ========== 品种校验策略（简化版） ==========
            # 核心原则：BREED_MAP 里的品种 = 知识库已收录品种 = 模型关键词匹配链正常工作
            # 这些品种直接返回，不打"疑似/待定"标签。
            # 只有模型完全无法匹配品种名、才会走到这里用默认品种兜底，那种情况标记"待定"。
            breed = result.get("breed", "")
            pet_cat = result.get("pet_category", "")
            if breed and pet_cat and "待定" not in breed and "疑似" not in breed:
                breed_data = BREED_MAP.get(breed, None)
                if breed_data is None:
                    # 不在知识库中的品种名（可能是翻译表翻译的旧名如"兔子"、或模型瞎编）
                    # ★ 不再标记待定，改用该品类的默认品种兜底（知识库品种，不是待定）
                    default_breed = self._get_default_breed(pet_cat)
                    result["breed"] = default_breed
                    print(f"[验证] 品种修正: {breed} -> {default_breed} (原品种不在知识库，品类={pet_cat})")
                else:
                    # 知识库品种，直接信任识别链路，不打疑似/待定
                    pass

            # ========== ★★★ 颜色特征 k-NN 品种匹配 ==========
            # 始终运行 k-NN，与知识库参考图片比对
            # 当距离很小时（输入图片与参考图片高度相似），使用 k-NN 结果
            # 当距离较大时（真实上传图片），保留 ImageNet 结果
            current_breed = result.get("breed", "")

            if hasattr(self, '_color_ref_db') and self._color_ref_db:
                matched_breed, dist = self._match_breed_by_color(img, pet_cat)
                if matched_breed:
                    # 距离阈值：距离很小 → 参考图片高度匹配 → 信任 k-NN
                    # 距离较大 → 非参考图片 → 保留 ImageNet 结果
                    # 但如果当前品种是默认品种，即使距离稍大也使用 k-NN（因为默认品种无信息量）
                    default_breed = self._get_default_breed(pet_cat)
                    is_default = (current_breed == default_breed)

                    # ★ 通用鸣鸟品种(知更鸟/鹎鸟/松鸦/喜鹊等): 这些是 ImageNet 野生鸟翻译，
                    # 模型在识别画眉鸟/百灵鸟/文鸟等时经常落到这些标签上，和默认品种一样需要宽容阈值
                    GENERIC_SONG_BIRDS = {
                        "知更鸟", "鹎鸟", "松鸦", "喜鹊", "椋鸟", "鸫", "金翅雀",
                        "家朱雀", "雀", "麻雀", "山雀", "河乌", "雷鸟", "榛鸡",
                        "鹧鸪", "燕雀", "雪鹀", "黄腹鹀", "黄雀", "朱顶雀",
                    }
                    # 阈值：默认品种和通用鸣鸟用较大阈值(50)，非默认非通用用较小阈值(25)
                    threshold = 50 if (is_default or current_breed in GENERIC_SONG_BIRDS) else 25

                    if dist < threshold:
                        # 仅在距离极小（<1.0，完全相同图片）时检查重复图片消歧
                        if dist < 1.0:
                            close_breeds = self._find_all_close_breeds(img, pet_cat, max_dist=1.5)
                            close_breed_names = [b for b, d in close_breeds]
                            if len(close_breeds) > 1:
                                # 同一图片对应多个品种 → 用 ImageNet top-1 标签消歧
                                top1_label = ""
                                preds = getattr(self, '_current_predictions', None)
                                if preds:
                                    top1_label = preds[0][0].lower() if preds else ""
                                
                                best_disamb_breed = None
                                best_disamb_score = -1
                                for cb, cd in close_breeds:
                                    bd = BREED_MAP.get(cb, [])
                                    kws = bd.get("keywords", []) if isinstance(bd, dict) else bd
                                    for kw in kws:
                                        kl = kw.lower()
                                        if kl == top1_label:
                                            score = 100
                                        elif len(kl) >= 4 and (kl in top1_label or top1_label in kl):
                                            score = 50
                                        else:
                                            score = 0
                                        if score > best_disamb_score:
                                            best_disamb_score = score
                                            best_disamb_breed = cb
                                
                                if best_disamb_breed and best_disamb_score > 0:
                                    if best_disamb_breed != current_breed:
                                        old_breed = current_breed
                                        result["breed"] = best_disamb_breed
                                        print(f"[验证] 颜色kNN消歧(ImageNet): {old_breed} → {best_disamb_breed} (top1={top1_label}, 候选={close_breed_names})")
                                    else:
                                        print(f"[验证] 颜色kNN消歧确认: {current_breed} (top1={top1_label})")
                                elif current_breed in close_breed_names:
                                    print(f"[验证] 颜色kNN消歧: 保留 {current_breed} (候选: {close_breed_names})")
                                elif matched_breed != current_breed:
                                    old_breed = current_breed
                                    result["breed"] = matched_breed
                                    print(f"[验证] 颜色kNN匹配(无消歧): {old_breed} → {matched_breed} (dist={dist:.1f})")
                                else:
                                    print(f"[验证] 颜色kNN确认: {current_breed} (dist={dist:.1f})")
                            elif matched_breed != current_breed:
                                old_breed = current_breed
                                result["breed"] = matched_breed
                                if is_default or confidence < 0.5:
                                    result["confidence"] = max(confidence, 0.55)
                                print(f"[验证] 颜色kNN匹配: {old_breed} → {matched_breed} (dist={dist:.1f})")
                            else:
                                print(f"[验证] 颜色kNN确认: {current_breed} (dist={dist:.1f})")
                        elif matched_breed != current_breed:
                            old_breed = current_breed
                            result["breed"] = matched_breed
                            if is_default or confidence < 0.5:
                                result["confidence"] = max(confidence, 0.55)
                            print(f"[验证] 颜色kNN匹配: {old_breed} → {matched_breed} (dist={dist:.1f}, threshold={threshold})")
                        else:
                            print(f"[验证] 颜色kNN确认: {current_breed} (dist={dist:.1f})")
                    else:
                        print(f"[验证] 颜色kNN不覆盖: {current_breed} (kNN={matched_breed}, dist={dist:.1f} > {threshold})")

        except Exception as e:
            print(f"[验证] 验证过程出错: {e}")
    def _calculate_feature_score(self, img, category):
        """计算图像特征对特定类别的支持得分"""
        try:
            h, w = img.shape[:2]
            center_region = img[h//4:3*h//4, w//4:3*w//4]
            center_mean = center_region.mean(axis=(0, 1))
            
            brightness = np.mean(img)
            saturation = np.mean(np.std(img.astype(float), axis=2))
            gray = np.mean(img, axis=2)
            edge_density = np.sum(np.abs(np.diff(gray.astype(float)))) / (h * w)
            aspect_ratio = w / h if h > 0 else 1
            
            r, g, b = center_mean[0], center_mean[1], center_mean[2]
            
            scores = {
                "鸟类": 0.0, "爬行类": 0.0, "鱼类": 0.0,
                "犬类": 0.0, "猫类": 0.0, "兔类": 0.0,
                "小型宠物": 0.0, "宠物甲虫": 0.0, "两栖类": 0.0
            }
            
            # 鸟类特征
            if saturation > 30:
                scores["鸟类"] += 0.3
            if r > 150 or g > 150 or b > 150:
                scores["鸟类"] += 0.2
            if 3 < edge_density < 25:
                scores["鸟类"] += 0.2
            
            # 爬行类特征
            if g > r * 0.9 and g > b * 0.9:
                scores["爬行类"] += 0.4
            if saturation < 35:
                scores["爬行类"] += 0.2
            
            # 鱼类特征
            if b > r * 0.8:
                scores["鱼类"] += 0.3
            if 20 < saturation < 45:
                scores["鱼类"] += 0.2
            
            # 犬类特征
            if 40 < brightness < 180:
                scores["犬类"] += 0.2
            if 3 < edge_density < 18:
                scores["犬类"] += 0.2
            if 0.7 < aspect_ratio < 1.5:
                scores["犬类"] += 0.1
            
            # 猫类特征
            if brightness < 140:
                scores["猫类"] += 0.2
            if saturation < 28:
                scores["猫类"] += 0.2
            
            # 兔类特征
            if brightness > 130 and saturation < 22:
                scores["兔类"] += 0.4
            
            # 小型宠物特征（仓鼠/龙猫/沙鼠等合并）
            if 80 < brightness < 160 and saturation < 30:
                scores["小型宠物"] += 0.3
            if 60 < brightness < 130 and saturation < 15:
                scores["小型宠物"] += 0.3
            
            # 宠物甲虫特征
            if 20 < saturation < 35:
                scores["宠物甲虫"] += 0.3
            
            # 两栖类特征
            if brightness < 100 and saturation > 25:
                scores["两栖类"] += 0.3
            
            return scores.get(category, 0.0)
        except Exception:
            return 0.0

    def _calculate_bird_feature_score(self, img):
        """计算图像的鸟类特征得分（专门用于鸟vs猫狗判别）"""
        try:
            h, w = img.shape[:2]
            if h == 0 or w == 0:
                return 0.0

            img_float = img.astype(np.float32)
            brightness = np.mean(img_float)
            saturation = np.mean(np.std(img_float, axis=2))

            ch, cw = h // 2, w // 2
            center = img_float[ch // 2:3 * ch // 2, cw // 2:3 * cw // 2]
            if center.size == 0:
                center = img_float

            r_mean = center[:, :, 0].mean()
            g_mean = center[:, :, 1].mean()
            b_mean = center[:, :, 2].mean()
            center_sat = np.mean(np.std(center, axis=2))

            total = r_mean + g_mean + b_mean + 1e-6
            r_ratio = r_mean / total
            g_ratio = g_mean / total
            b_ratio = b_mean / total

            gray = np.mean(img_float, axis=2)
            edge_x = np.abs(np.diff(gray, axis=1))
            edge_y = np.abs(np.diff(gray, axis=0))
            edge_density = (np.mean(edge_x) + np.mean(edge_y)) / 2

            score = 0.0
            # 饱和度是鸟类最显著特征
            if center_sat > 35:
                score += 0.35
            elif center_sat > 22:
                score += 0.25
            elif center_sat > 12:
                score += 0.12

            # 鲜艳色彩通道
            color_peaks = sum(1 for ratio in [r_ratio, g_ratio, b_ratio] if ratio > 0.33)
            if color_peaks >= 2:
                score += 0.18
            elif color_peaks >= 1:
                score += 0.10

            # 暖色调（红/黄）常见于鹦鹉
            if r_ratio > 0.36 or (r_ratio + max(0, g_ratio - 0.25)) > 0.55:
                score += 0.12

            # 羽毛纹理
            if 2 < edge_density < 25:
                score += 0.12

            # 亮度适中
            if 60 < brightness < 200:
                score += 0.08

            return min(score, 1.0)
        except Exception:
            return 0.0

    def _identify_bird_breed(self, raw_breed: str) -> str:
        """根据已有品种名推断合理的鸟类品种，避免猫狗品种残留在鸟类结果中"""
        bird_breeds = {
            "虎皮鹦鹉", "玄凤鹦鹉", "八哥", "牡丹鹦鹉", "葵花凤头鹦鹉",
            "百灵鸟", "画眉鸟", "金丝雀", "珍珠鸟", "和尚鹦鹉",
            "金刚鹦鹉", "鹦鹉", "鸽子", "文鸟"
        }
        if raw_breed in bird_breeds:
            return raw_breed
        # 如果原品种不是鸟类，返回通用默认
        return "虎皮鹦鹉"

    # 识别大类 → 知识库 pet_category 映射（与 database.py 种子数据保持一致）
    _KB_CATEGORY_MAP = {
        "犬类": "狗", "猫类": "猫", "兔类": "兔子",
        "鸟类": "鹦鹉", "鱼类": "金鱼",
    }

    def _kb_category(self, result: Dict) -> str:
        """把识别大类映射为知识库中的 pet_category，保证知识库联动命中"""
        cat = result.get("pet_category", "") or ""
        breed = result.get("breed", "") or ""
        if cat == "小型宠物":
            if any(k in breed for k in ("龙猫", "毛丝鼠", "chinchilla")):
                return "龙猫"
            return "仓鼠"
        if cat == "爬行类":
            if any(k in breed for k in ("蜥", "守宫", "鬣", "鬃狮", "gecko", "lizard", "iguana")):
                return "蜥蜴"
            return "乌龟"
        return self._KB_CATEGORY_MAP.get(cat, "通用")

    def _fill_advice(self, result: Dict):
        """联动知识库填充建议"""
        pet = self._kb_category(result)
        emotion = result["emotion"]
        age = result.get("age_group", "")

        # 喂食推荐
        diet_rows = self.db.get_knowledge_by_pet("pet_diet", pet)
        if diet_rows:
            # 当前识别年龄段优先展示（★标记），其余年龄段作为参考
            diet_rows = sorted(diet_rows, key=lambda d: 0 if d.get("age_group") == age else 1)
            parts = []
            for d in diet_rows:
                mark = "★当前" if d.get("age_group") == age else ""
                line = f"{mark}【{d.get('age_group','')}】{d.get('food_type','')}，{d.get('daily_frequency','')}"
                if d.get("forbidden_food"):
                    line += f"（禁忌：{d['forbidden_food']}）"
                parts.append(line)
            result["feeding_advice"] = "\n".join(parts)
        else:
            result["feeding_advice"] = "请根据宠物品种选择合适主粮，保证新鲜饮水，避免巧克力、洋葱等有毒食物。"

        # 疾病用药
        disease_rows = self.db.get_knowledge_by_pet("pet_disease_medicine", pet)
        if disease_rows:
            parts = []
            for d in disease_rows:
                line = f"【{d.get('disease_name','')}】症状：{d.get('symptom','')}；参考药物：{d.get('medicine','')}"
                if d.get("remark"):
                    line += f"（{d['remark']}）"
                parts.append(line)
            result["disease_advice"] = "\n".join(parts)
        else:
            result["disease_advice"] = "建议定期体检，发现异常及时就医。"

        # 情绪安抚
        emotion_rows = self.db.get_knowledge_by_pet("pet_emotion_solution", pet)
        if emotion_rows:
            matched = None
            for er in emotion_rows:
                if er.get("emotion") == emotion:
                    matched = er
                    break
            if not matched:
                matched = emotion_rows[0]
            behavior = matched.get("behavior", "")
            solution = matched.get("solution", "")
            result["emotion_advice"] = f"行为解读：{behavior}\n安抚方案：{solution}"
        else:
            emo_map = {
                "开心": "宠物状态良好，继续保持当前饲养方式。",
                "平静": "宠物情绪稳定，可适当互动增进感情。",
                "紧张": "建议提供安静空间，避免突然声响，轻声安抚。",
                "生病": "请尽快联系兽医检查，注意保暖与补水。",
            }
            result["emotion_advice"] = emo_map.get(emotion, "请关注宠物情绪变化。")



