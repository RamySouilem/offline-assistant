"""Choose the library for a question: iFixit for repairs, Wikipedia for everything else.

Compares the question with examples of both kinds, using the search model that is
already in memory. That takes milliseconds, where asking the language model takes
seconds. The model is multilingual, so a few examples in each language are enough.
"""

import numpy as np

from assistant.embed import Embedder

# None of these is in the test questions.
REPAIR = """
how do I change the battery of an iphone 7
my surface pro 4 won't turn on
macbook pro 2015 fan replacement
the screen of my kindle is cracked
there's no sound from the left speaker of my tv
washing machine doesn't drain
which screwdriver do I need to open a ps5
how do I open a thinkpad t480
laptop gets hot and shuts down
Honda Civic 2012 brake pads
broken zipper on my jacket
nintendo switch joycon drift
can I add more RAM to a mac mini
what battery does a casio f-91w take
Mon iPhone 7 ne charge plus
Comment remplacer l'écran d'un Huawei P30 ?
Mon lave-vaisselle fuit
batterie Galaxy S10
Le bouton power de ma tablette est cassé
Quels outils pour ouvrir une PS4 ?
Mon ordinateur portable ne s'allume plus
Changer les plaquettes de frein d'une Clio
شاشة هاتف هواوي P30 مكسورة
كيف أغير بطارية آيفون 7؟
الغسالة لا تعمل
سماعة الهاتف لا تعمل
كيف أفتح جهاز بلايستيشن 4؟
اللابتوب يسخن كثيرا
""".strip().splitlines()
GENERAL = """
who invented the light bulb
what is the capital of canada
how does a jet engine work
when did the roman empire fall
why do we dream
what is machine learning
how many people live in india
who was marie curie
what causes rust
difference between weather and climate
history of the internet
what is the largest planet
how do bees make honey
symptoms of the flu
how does a touchscreen work
Qui était Molière ?
Quelle est la population du Maroc ?
Pourquoi le ciel est-il noir la nuit ?
Comment fonctionne une pile électrique ?
C'est quoi un volcan ?
Quand a commencé la Révolution française ?
Quel est le plus grand océan ?
من هو صلاح الدين الأيوبي؟
ما هي عاصمة المغرب؟
كيف تعمل الطائرة؟
لماذا يحدث الكسوف؟
متى تأسست الأمم المتحدة؟
ما هو الذكاء الاصطناعي؟
""".strip().splitlines()


class Router:
    def __init__(self, embedder: Embedder):
        repair, general = (
            np.mean([embedder.query(line) for line in lines], axis=0) for lines in (REPAIR, GENERAL)
        )
        # Positive on the repair side of the point halfway between both averages.
        self._direction = repair - general
        self._middle = float((repair + general) @ self._direction / 2)

    def is_repair(self, vector: np.ndarray) -> bool:
        return float(vector @ self._direction) > self._middle
