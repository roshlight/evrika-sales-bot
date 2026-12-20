"""Download all accessible Google Sheets tabs into local CSVs for analysis and skill compilation."""
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "SOURCE_MATERIALS" / "parsed_sheets"
OUT.mkdir(parents=True, exist_ok=True)

DOC1 = "1YFK1MbjBj95071WGAE9Ng4kHgxGiVgaGn1JO3f3iIY4"
DOC2 = "1Go-rK4bbiD5hatMOas5-xiZXXOKUCWPtotSXftNPGVM"

SHEETS = [
    (DOC1, "260123000", "00_Nachnite_zdes", "Начните здесь"),
    (DOC1, "260123001", "01_Obshiy_razbor", "Общий разбор"),
    (DOC1, "260123002", "02_Zvonki", "Звонки"),
    (DOC1, "260123003", "03_Hod_razgovorov", "Ход разговоров"),
    (DOC1, "260123004", "04_Voprosy", "Вопросы"),
    (DOC1, "260123005", "05_Vozrazheniya", "Возражения"),
    (DOC1, "260123006", "06_Pretenzii_i_negativ", "Претензии и негатив"),
    (DOC1, "260123007", "07_Polnye_razbory", "Полные разборы"),
    (DOC1, "260123008", "08_Rasshifrovki", "Расшифровки"),
    (DOC1, "260123009", "09_Dokumenty", "Документы"),
    (DOC1, "260123010", "10_Ohvat_i_ogranicheniya", "Охват и ограничения"),
    (DOC1, "260123011", "11_Podschety", "Подсчеты"),
    (DOC1, "260123020", "20_Tipy_obrasheniy", "Типы обращений"),
    (DOC1, "260123021", "21_Scenarii_dlya_bota", "Сценарии для бота"),
    (DOC1, "260123022", "22_Metod_dlya_bota", "Метод для бота"),
    (DOC1, "260123023", "23_Granicy_otvetov_bota", "Границы ответов бота"),
    (DOC1, "260123024", "24_Primery_dlya_obucheniya", "Примеры для обучения"),
    (DOC1, "260123025", "25_Podrobnye_scenarii", "Подробные сценарии"),
    (DOC1, "260123026", "26_Kontekst_razgovorov", "Контекст разговоров"),
    (DOC1, "27_Pravila_scenariev" if False else "260123027", "27_Pravila_scenariev", "Правила сценариев"),
    (DOC1, "1038353847", "28_Zadacha2_Tipy_i_dialogi", "Задача 2. Типы и диалоги"),
    (DOC1, "260123028", "29_Plohie_i_spornye_dialogi", "Плохие и спорные диалоги"),
    (DOC2, "260123029", "30_Korotkiy_variant", "КОРОТКИЙ ВАРИАНТ"),
    (DOC2, "1566260695", "31_Nachnite_zdes_2", "Начните здесь (таблица 2)"),
    (DOC2, "1055743479", "32_Novye_klienty", "Новые клиенты"),
    (DOC2, "1095797019", "33_Prodlenie", "Продление"),
    (DOC2, "379495909", "34_Rech_Poliny", "Речь Полины"),
    (DOC2, "225145263", "35_Usloviya_dlya_otvetov", "Условия для ответов"),
    (DOC2, "1330495433", "36_Proverka_scenariev", "Проверка сценариев"),
]


def main():
    manifest = []
    for doc, gid, slug, title in SHEETS:
        url = f"https://docs.google.com/spreadsheets/d/{doc}/export?format=csv&gid={gid}"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read()
        text = raw.decode("utf-8", errors="replace")
        path = OUT / f"{slug}.csv"
        path.write_text(text, encoding="utf-8")
        lines = text.splitlines()
        manifest.append({
            "slug": slug,
            "title": title,
            "doc": doc,
            "gid": gid,
            "path": str(path.relative_to(ROOT)),
            "bytes": len(raw),
            "lines": len(lines),
            "header": lines[0] if lines else "",
        })
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Downloaded {len(manifest)} sheets to {OUT}")


if __name__ == "__main__":
    main()
