"""Recognise French and Arabic questions, so that the model can be told which language to use.

Told only to use "the language of the question", the small model often answers short
questions in English, because everything else it reads is English.
"""

import re

# Small words, and the names of parts that short questions like "batterie Nokia 6" consist of.
FRENCH = frozenset(
    """
    le la les un une des du de au aux et ou mon ma mes ton ta son sa ses notre nos votre vos
    ce cette ces je il elle on nous vous qui que qu quel quelle quels quelles quoi où quand
    comment combien pourquoi est sont ai fait faire peut peux faut ne pas plus sans avec
    pour dans sur sous chez après avant changer remplacer réparer ouvrir démonter enlever
    nettoyer installer allume charge marche fonctionne cassé cassée bloqué hs panne pièce outil
    outils batterie pile écran vitre coque clavier souris haut-parleur vibreur chargeur prise
    casque bouton boutons caméra appareil téléphone ordinateur portable tablette montre voiture
    imprimante disque dur mémoire carte mère ventilateur lave-linge réfrigérateur aspirateur
    """.split()
)
# Words in both lists cancel each other out.
ENGLISH = frozenset(
    """
    the an is are was my your his her its our their this that these those i you he she it we they
    who what which when where why how do does did can could will would should not no without with
    for in on under of to from and or but if replace replacing repair fix open remove clean
    install change turn turns broken stuck dead won't doesn't isn't battery screen keyboard
    speaker charger charging port button camera phone laptop tablet watch car printer drive
    memory motherboard fan loud hot
    """.split()
)


def detect(question: str) -> str | None:
    """Return "French" or "Arabic", or None for English and everything else."""
    if len(re.findall(r"[\u0600-\u06ff]", question)) > 1:
        return "Arabic"
    text = question.lower().replace("’", "'")
    words = re.findall(r"\b[^\W\d_]+(?:[-'][^\W\d_]+)*\b", text)
    # l'écran, d'un, qu'il: also counts when the word after it isn't in the list.
    elided = [word for word in words if re.match(r"(?:[cdjlmnst]|qu)'", word)]
    french = len(elided) + sum(word in FRENCH for word in words)
    english = sum(word in ENGLISH for word in words)
    return "French" if french > english else None
