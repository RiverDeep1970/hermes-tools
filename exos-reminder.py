#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rappel Exos - imprime un message court (stdout) a livrer par le cron no_agent.

Usage:
    python3 exos-reminder.py travail   # nudges pendant les heures de travail
    python3 exos-reminder.py maison    # seance du soir a la maison

Silencieux si rien de programme / tout est deja fait.
"""
import json
import os
import sys
import datetime

EXOS_DIR = os.environ.get("EXOS_DIR", os.path.expanduser("~/.hermes/exos"))
CONFIG = os.path.join(EXOS_DIR, "exercices.json")
LOG_DIR = os.path.join(EXOS_DIR, "log")
URL = "https://exos.riverdeep1970.xyz/"


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def main():
    mode = (sys.argv[1] if len(sys.argv) > 1 else "travail").lower()
    lieu = "maison" if mode == "maison" else "travail"

    cfg = load_json(CONFIG, {})
    today = datetime.datetime.now().strftime("%Y-%m-%d")
    dow = datetime.date.today().weekday() + 1
    log = load_json(os.path.join(LOG_DIR, today + ".json"), {"faits": {}})
    faits = log.get("faits", {})

    lignes = []
    for ex in cfg.get("exercices", []):
        if ex.get("lieu") != lieu or ex.get("actif") is False:
            continue
        jours = ex.get("jours")
        if jours is not None and dow not in jours:
            continue
        cible = int(ex.get("frequence", 1) or 1)
        fait = len(faits.get(ex.get("id"), []))
        if fait < cible:
            lignes.append("- %s (%s) : %d/%d" % (ex.get("nom"), ex.get("duree", ""), fait, cible))

    if not lignes:
        return  # silencieux

    if lieu == "travail":
        entete = "Pause exos (travail)"
    else:
        entete = "Seance exos du soir (maison)"

    print("%s\n%s\n\nOuvrir : %s" % (entete, "\n".join(lignes), URL))


if __name__ == "__main__":
    main()
