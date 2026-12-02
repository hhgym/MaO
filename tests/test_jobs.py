import pytest

from mao_cli import jobs as j
from mao_cli.config import ConfigurationError, load_config


def make_cfg():
    return {
        "datasets": [{"name": "orga", "sql": "x", "enabled": False}, {"name": "rooms", "sql": "y"}],
        "exports": [
            {"id": "teilnehmende", "from_dataset": "orga", "enabled": True,
             "output": {"path": "db/Teilnehmende/Teilnehmende.csv"},
             "splits": [{"name": "klasse", "filename_template": "db/Teilnehmende/Klasse/T-{key}.csv",
                         "macro": {"tex_path": "db/Include/Tabellen-Teilnehmende-Klasse.tex"}}]},
            {"id": "raeume", "from_dataset": "rooms", "enabled": True,
             "output": {"path": "db/Basis/Raeume.csv"}, "macro": {"tex_path": "db/Include/Tabellen-Raeume.tex"}},
            {"id": "rangliste", "from_dataset": "orga", "enabled": True, "output": {"path": "db/Rangliste/R.csv"}},
        ],
        "latex": {"db_dir": "db", "jobs": [
            {"name": "teil", "workdir": "T", "tex": "@tex/Teil/Teil.tex", "enabled": False},
            {"name": "raum", "workdir": "R", "tex": "@tex/Raum/Raum.tex", "enabled": True},
            {"name": "fest", "workdir": "F", "tex": "@tex/Fest/Fest.tex", "exports": ["rangliste"]},
        ]},
    }


def test_detects_exports_from_template_and_includes(tmp_path, tex):
    cfg = make_cfg()
    jobs = {x["name"]: x for x in cfg["latex"]["jobs"]}
    assert j.job_exports(cfg, jobs["teil"], tmp_path, tex) == {"teilnehmende", "raeume"}  # template.tex lädt Raeume.csv
    assert j.job_exports(cfg, jobs["raum"], tmp_path, tex) == {"raeume"}
    assert j.job_exports(cfg, jobs["fest"], tmp_path, tex) == {"rangliste"}  # explizit


def test_explicit_unknown_export_is_an_error(tmp_path, tex):
    cfg = make_cfg()
    cfg["latex"]["jobs"][2]["exports"] = ["gibt-es-nicht"]
    with pytest.raises(ConfigurationError):
        j.job_exports(cfg, cfg["latex"]["jobs"][2], tmp_path, tex)


def test_restrict_exports_enables_only_needed_and_their_datasets(tmp_path, tex):
    cfg = make_cfg()
    cfg["latex"]["jobs"][0]["enabled"] = False
    needed = j.restrict_exports(cfg, tmp_path, tex)  # aktiv: raum, fest
    assert needed == {"raeume", "rangliste"}
    assert [e["enabled"] for e in cfg["exports"]] == [False, True, True]
    assert {d["name"]: d["enabled"] for d in cfg["datasets"]} == {"orga": True, "rooms": True}  # Dataset für 'rangliste' aktiviert


def test_restrict_exports_keeps_enabled_exports_when_unknown(tmp_path, tex):
    cfg = make_cfg()
    cfg["latex"]["jobs"][1]["tex"] = "@tex/Gibts/Nicht.tex"
    assert j.restrict_exports(cfg, tmp_path, tex) is None
    assert all(e["enabled"] for e in cfg["exports"])


def test_missing_outputs_lists_absent_files(tmp_path):
    cfg = make_cfg()
    (tmp_path / "db/Basis").mkdir(parents=True)
    (tmp_path / "db/Basis/Raeume.csv").write_text("a", encoding="utf-8")
    assert j.missing_outputs(cfg, tmp_path, {"raeume"}) == ["raeume: db/Include/Tabellen-Raeume.tex"]


def test_comments_in_templates_are_ignored(tmp_path, tex):
    (tex / "base" / "template.tex").write_text("% \\MaOdb Basis/Raeume.csv\n", encoding="utf-8")
    cfg = make_cfg()
    assert j.job_exports(cfg, cfg["latex"]["jobs"][0], tmp_path, tex) == {"teilnehmende"}


def test_restrict_exports_adds_extra_and_falls_back_to_enabled_when_unknown(tmp_path, tex):
    cfg = make_cfg()
    cfg["exports"][0]["enabled"] = False
    cfg["latex"]["jobs"][1]["enabled"] = True  # raum → raeume
    cfg["latex"]["jobs"][0]["enabled"] = False
    cfg["latex"]["jobs"][2]["enabled"] = False
    assert j.restrict_exports(cfg, tmp_path, tex, extra=["teilnehmende"]) == {"raeume", "teilnehmende"}
    assert [e["enabled"] for e in cfg["exports"]] == [True, True, False]
    cfg = make_cfg()
    cfg["latex"]["jobs"][1]["tex"] = "@tex/Gibts/Nicht.tex"
    cfg["exports"][2]["enabled"] = False
    assert j.restrict_exports(cfg, tmp_path, tex, extra=["rangliste"]) is None
    assert [e["enabled"] for e in cfg["exports"]] == [True, True, True]  # aktivierte + extra


def test_template_without_data_reference_needs_no_export(tmp_path):
    tex = tmp_path / "tex"
    (tex / "Hinweise").mkdir(parents=True)
    (tex / "base").mkdir()
    (tex / "Hinweise" / "Hinweise.tex").write_text("\\input{template.tex}\n\\input{Inhalt.tex}\n", encoding="utf-8")
    (tex / "base" / "template.tex").write_text("\\usepackage{tikz}\n", encoding="utf-8")
    (tex / "base" / "Inhalt.tex").write_text("Hinweise für \\MaO\n", encoding="utf-8")
    cfg = make_cfg()
    job = {"name": "hinweise", "workdir": "H", "tex": "@tex/Hinweise/Hinweise.tex"}
    cfg["latex"]["jobs"] = [job]
    assert j.job_exports(cfg, job, tmp_path, tex) == set()
    assert j.restrict_exports(cfg, tmp_path, tex) == set()
    assert not any(e["enabled"] for e in cfg["exports"])
    (tex / "base" / "Inhalt.tex").write_text("\\DTLloaddb{x}{\\MaOdb Anderes/Datei.csv}\n", encoding="utf-8")
    assert j.job_exports(cfg, job, tmp_path, tex) is None  # Datenbezug, aber unbekannter Export → wie bisher


def test_explicit_empty_exports_means_none(tmp_path, tex):
    cfg = make_cfg()
    job = {"name": "leer", "workdir": "F", "tex": "@tex/Fest/Fest.tex", "exports": []}
    assert j.job_exports(cfg, job, tmp_path, tex) == set()


OBERSTUFE_DOKUMENTE = {
    "Einsatz-Oberstufe/Einsatz-Oberstufe.csv": {"einsatz_oberstufe"},
    "Einsatz-Oberstufe/Einsatz-Oberstufe-Gruppe-1.csv": {"einsatz_oberstufe"},
    "Einsatz-Oberstufe/Einsatz-Oberstufe-Klasse.csv": {"einsatz_oberstufe_klasse"},
    "Einsatz-Oberstufe/Einsatz-Oberstufe-Raum.csv": {"einsatz_oberstufe_raum"},
    "Einsatz-Oberstufe/Einsatz-Oberstufe-Anwesenheit.csv": {"einsatz_oberstufe_anwesenheit"},
    "Einsatz-Oberstufe/Einsatz-Oberstufe-Anwesenheit-Gruppe-1.csv": {"einsatz_oberstufe_anwesenheit"},
}


@pytest.mark.parametrize("csv", sorted(OBERSTUFE_DOKUMENTE))
def test_default_pipeline_oberstufe_exports_are_told_apart(tmp_path, csv):
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    tex = tmp_path / "tex"
    (tex / "Doc").mkdir(parents=True)
    (tex / "Doc" / "Doc.tex").write_text(f"\\DTLloaddb[]{{x}}{{\\MaOdb {csv}}}\n", encoding="utf-8")
    job = {"name": "doc", "workdir": "D", "tex": "@tex/Doc/Doc.tex"}
    assert j.job_exports(cfg, job, tmp_path, tex) == OBERSTUFE_DOKUMENTE[csv]


def test_default_pipeline_oberstufe_jobs_and_exports_exist():
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    jobs = {x["name"]: x for x in cfg["latex"]["jobs"]}
    for name in ("oberstufe_anwesenheitslisten", "oberstufe_einteilungslisten", "oberstufe_uebersicht", "aufsichten_schueler"):
        assert jobs[name]["tex"].startswith("@tex/")
    ids = {j.export_id(e) for e in cfg["exports"]}
    assert {"einsatz_oberstufe", "einsatz_oberstufe_klasse", "einsatz_oberstufe_raum"} <= ids
    sql = next(d["sql"] for d in cfg["datasets"] if d["name"] == "einsatz_oberstufe")
    assert "AS entitaet" in sql


def test_default_pipeline_kopierliste_dataset_uses_view_with_gesamt_last_and_int_cast():
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    ds = next(d for d in cfg["datasets"] if d["name"] == "kopierliste")
    assert "{{table.kopierliste_view}}" in ds["sql"] and "ORDER BY (raum = 'GESAMT')" in ds["sql"]
    assert {f"stufe_{n}" for n in range(5, 13)} | {"gesamt"} <= set(ds["cast"])
    assert all(v == "Int64" for v in ds["cast"].values())
    exp = next(e for e in cfg["exports"] if e["id"] == "kopierliste")
    assert exp["from_dataset"] == "kopierliste"


def test_default_pipeline_raum_anwesenheitslisten_exports(tmp_path):
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    tex = tmp_path / "tex"
    (tex / "Raum-Anwesenheitslisten").mkdir(parents=True)
    (tex / "Raum-Anwesenheitslisten" / "Raum-Anwesenheitslisten.tex").write_text(
        "\\input{\\MaOdb Include/Tabellen-Teilnehmende-Raum.tex}\n"
        "\\DTLloaddb{Aufsichten}{\\MaOdb Aufsichten/Aufsichten-Raeume.csv}\n"
        "\\DTLloaddb{OberstufeRaum}{\\MaOdb Einsatz-Oberstufe/Einsatz-Oberstufe-Raum.csv}\n", encoding="utf-8")
    job = {"name": "anwesenheitslisten", "workdir": "D", "tex": "@tex/Raum-Anwesenheitslisten/Raum-Anwesenheitslisten.tex"}
    assert j.job_exports(cfg, job, tmp_path, tex) == {
        "teilnehmende_raum", "aufsichten_lehrkraefte_nach_raum", "einsatz_oberstufe_raum"}
    ex = next(e for e in cfg["exports"] if j.export_id(e) == "teilnehmende_raum")
    assert ex["sort_by"] == ["raum", "vorname", "nachname"]
    assert ex["splits"][0]["macro"]["list_macro"] == "TeilnehmendeRaumListe"


def test_default_pipeline_aufsichten_raumkontrolle_job(tmp_path):
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    job = next(x for x in cfg["latex"]["jobs"] if x["name"] == "aufsichten_raumkontrolle")
    assert job["tex"] == "@tex/Aufsichten-Raumkontrolle/Aufsichten-Raumkontrolle.tex" and job["define_mao"] is True
    assert job["pdf_name"] == "MaO_{mao}_Aufsichten-Raumkontrolle"
    tex = tmp_path / "tex"
    (tex / "Aufsichten-Raumkontrolle").mkdir(parents=True)
    (tex / "Aufsichten-Raumkontrolle" / "Aufsichten-Raumkontrolle.tex").write_text(
        "\\input{\\MaOdb Include/Tabellen-Teilnehmende-Raum.tex}\n"
        "\\DTLloaddb{Aufsichten}{\\MaOdb Aufsichten/Aufsichten-Raeume.csv}\n"
        "\\DTLloaddb{OberstufeRaum}{\\MaOdb Einsatz-Oberstufe/Einsatz-Oberstufe-Raum.csv}\n", encoding="utf-8")
    assert j.job_exports(cfg, job, tmp_path, tex) == {
        "teilnehmende_raum", "aufsichten_lehrkraefte_nach_raum", "einsatz_oberstufe_raum"}


def test_default_pipeline_kopierliste_externe(tmp_path):
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    ds = next(d for d in cfg["datasets"] if d["name"] == "kopierliste_externe")
    assert "{{table.kopierliste_externe_view}}" in ds["sql"] and "ORDER BY (raum = 'GESAMT')" in ds["sql"]
    assert set(ds["cast"]) == {"stufe_3", "stufe_4", "stufe_5", "stufe_6", "gesamt"}
    ex = next(e for e in cfg["exports"] if j.export_id(e) == "kopierliste_externe")
    assert ex["macro"]["list_macro"] == "Kopierexterneliste" and ex["macro"]["tex_path"].endswith("Tabellen-Kopierliste-Externe.tex")
    # Die Vorlage braucht beide Exporte; die Externen sind von den Hauptraeumen unterscheidbar
    tex = tmp_path / "tex"
    (tex / "Kopierliste").mkdir(parents=True)
    (tex / "Kopierliste" / "Kopierliste.tex").write_text(
        "\\input{\\MaOdb Include/Tabellen-Kopierliste.tex}\n"
        "\\input{\\MaOdb Include/Tabellen-Kopierliste-Externe.tex}\n", encoding="utf-8")
    job = {"name": "kopierliste", "workdir": "K", "tex": "@tex/Kopierliste/Kopierliste.tex"}
    assert j.job_exports(cfg, job, tmp_path, tex) == {"kopierliste", "kopierliste_externe"}
    (tex / "Kopierliste" / "Kopierliste.tex").write_text("\\input{\\MaOdb Include/Tabellen-Kopierliste.tex}\n", encoding="utf-8")
    assert j.job_exports(cfg, job, tmp_path, tex) == {"kopierliste"}


def test_default_pipeline_raumuebersicht_and_korrekturlisten(tmp_path):
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    gesamt = next(e for e in cfg["exports"] if j.export_id(e) == "teilnehmende_gesamt")
    assert gesamt["output"]["path"] == "db/Teilnehmende/Teilnehmendeliste.csv"
    assert gesamt["sort_by"] == ["stufe", "klasse", "vorname", "nachname"]
    assert "matrikelnummer" not in gesamt["output"]["columns"] and "raum" in gesamt["output"]["columns"]
    ds = next(d for d in cfg["datasets"] if d["name"] == "korrekturliste")
    assert "{{table.orga_view}}" in ds["sql"] and "stufengruppe" in ds["sql"] and "stufencode" in ds["sql"]
    kor = next(e for e in cfg["exports"] if j.export_id(e) == "korrekturliste")
    assert kor["from_dataset"] == "korrekturliste"
    assert kor["sort_by"] == ["stufencode", "vorname", "nachname"]
    sp = kor["splits"][0]
    assert sp["by"] == "stufengruppe" and sp["macro"]["list_macro"] == "KorrekturListe"
    assert sp["macro"]["entry_template"] == "{stufengruppe}/{stufencode}/{db}"
    tex = tmp_path / "tex"
    for name, body in {
        "Raumuebersicht": "\\DTLloaddb{Teilnehmendeliste}{\\MaOdb Teilnehmende/Teilnehmendeliste.csv}\n",
        "Korrekturlisten": "\\input{\\MaOdb Include/Tabellen-Korrekturliste.tex}\n",
    }.items():
        (tex / name).mkdir(parents=True)
        (tex / name / f"{name}.tex").write_text(body, encoding="utf-8")
    ru = {"name": "raumuebersicht", "workdir": "R", "tex": "@tex/Raumuebersicht/Raumuebersicht.tex"}
    ko = {"name": "korrekturlisten", "workdir": "K", "tex": "@tex/Korrekturlisten/Korrekturlisten.tex"}
    assert j.job_exports(cfg, ru, tmp_path, tex) == {"teilnehmende_gesamt"}
    assert j.job_exports(cfg, ko, tmp_path, tex) == {"korrekturliste"}


def test_korrekturliste_groups_oberstufe_and_sorts_by_name(tmp_path):
    import pandas as pd
    from pathlib import Path
    from mao_cli.exports import ExportPlan, run_exports
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    cfg["exports"] = [e for e in cfg["exports"] if j.export_id(e) == "korrekturliste"]
    rows = [(1, "Zorn", "Zoe", "11a", 11), (2, "Alt", "Max", "12b", 12), (3, "Bauer", "Ben", "5-1", 5), (4, "Alt", "Anna", "11b", 11)]
    df = pd.DataFrame(rows, columns=["tnr", "nachname", "vorname", "klasse", "stufe"])
    df["stufengruppe"] = df["stufe"].map(lambda s: "11-12" if s >= 11 else str(s))
    df["stufencode"] = df["stufe"].map(lambda s: f"{12 if s >= 11 else s:02d}")
    plan = ExportPlan(tmp_path)
    run_exports({"korrekturliste": df}, cfg, tmp_path, plan)
    outputs = {str(k).replace("\\", "/").split("db/", 1)[-1]: v[0].decode("utf-8") for k, v in plan.outputs.items()}
    ober = outputs["Korrekturliste/Korrekturliste-Stufe-11-12.csv"].splitlines()
    assert [line.split(";")[2] for line in ober[1:]] == ["Anna", "Max", "Zoe"]
    assert "Korrekturliste/Korrekturliste-Stufe-5.csv" in outputs
    macro = outputs["Include/Tabellen-Korrekturliste.tex"]
    assert "5/05/Korrekturliste-Stufe-Fuenf" in macro and "11-12/12/Korrekturliste-Stufe-EinsEins-EinsZwei" in macro


def test_default_pipeline_aushang_job_needs_no_exports(tmp_path):
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    job = next(x for x in cfg["latex"]["jobs"] if x["name"] == "aushang")
    assert job["tex"] == "@tex/Aushang/Aushang.tex" and job["define_mao"] is True
    assert job["pdf_name"] == "MaO_{mao}_Aushang"
    tex = tmp_path / "tex" / "Aushang"
    tex.mkdir(parents=True)
    (tex / "Aushang.tex").write_text("\\documentclass{article}\\begin{document}Aushang \\MaO\\end{document}\n", encoding="utf-8")
    assert j.job_exports(cfg, job, tmp_path, tmp_path / "tex") == set()   # Vorlage ohne Datenverweis


def test_wettbewerbstag_comes_from_runden_and_is_detected_by_aushang(tmp_path):
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    ds = next(d for d in cfg["datasets"] if d["name"] == "wettbewerbstag")
    assert "{{table.runden_table}}" in ds["sql"] and "runde_nr = 2" in ds["sql"] and "%d.%m.%Y" in ds["sql"]
    exp = next(e for e in cfg["exports"] if j.export_id(e) == "wettbewerbstag")
    assert exp["output"]["path"] == "db/Wettbewerb/Wettbewerbstag.csv" and exp["output"]["columns"] == ["datum", "ort"]
    job = next(x for x in cfg["latex"]["jobs"] if x["name"] == "aushang")
    tex = tmp_path / "tex" / "Aushang"
    tex.mkdir(parents=True)
    (tex / "Aushang.tex").write_text("\\IfFileExists{\\MaOdb Wettbewerb/Wettbewerbstag.csv}{}{}\n", encoding="utf-8")
    assert j.job_exports(cfg, job, tmp_path, tmp_path / "tex") == {"wettbewerbstag"}


def test_einsatz_oberstufe_anwesenheit_sorted_by_first_name_others_unchanged():
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    by_id = {j.export_id(e): e for e in cfg["exports"]}
    assert by_id["einsatz_oberstufe"]["sort_by"] == ["nachname", "vorname"]
    anw = by_id["einsatz_oberstufe_anwesenheit"]
    assert anw["from_dataset"] == "einsatz_oberstufe" and anw["sort_by"] == ["vorname", "nachname"]
    assert anw["output"]["path"] == "db/Einsatz-Oberstufe/Einsatz-Oberstufe-Anwesenheit.csv"
    assert anw["splits"][0]["filename_template"] == "db/Einsatz-Oberstufe/Einsatz-Oberstufe-Anwesenheit-Gruppe-{key}.csv"


def test_teilnehmende_raum_includes_external_participants():
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    ex = next(e for e in cfg["exports"] if j.export_id(e) == "teilnehmende_raum")
    assert ex["from_dataset"] == "teilnehmende_raum"
    ds = next(d for d in cfg["datasets"] if d["name"] == "teilnehmende_raum")
    sql = ds["sql"]
    assert "{{table.orga_view}}" in sql and "{{table.extern_teilnahmen_table}}" in sql and "{{table.extern_personen_table}}" in sql
    assert "UNION ALL" in sql and "(ext.)" in sql and "CONCAT('E', e.nr)" in sql
    assert sql.count("COLLATE utf8mb4_unicode_ci") == 12          # beide Teile der UNION gleich sortiert
    assert set(ds["cast"]) == {"stufe", "extern"}


def test_default_pipeline_abwesende_sorted_by_stufe_klasse_name():
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    ex = next(e for e in cfg["exports"] if j.export_id(e) == "abwesende")
    assert ex["sort_by"] == ["stufe", "klasse", "vorname", "nachname"] and "klasse" in ex["output"]["columns"]


def test_default_pipeline_abwesende_oberstufe():
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    ds = next(d for d in cfg["datasets"] if d["name"] == "abwesende_oberstufe")
    assert "e.anwesenheit = 0" in ds["sql"] and "o.matrikelnummer IS NULL" in ds["sql"]
    ex = next(e for e in cfg["exports"] if j.export_id(e) == "abwesende_oberstufe")
    assert ex["from_dataset"] == "abwesende_oberstufe" and ex["sort_by"] == ["klasse", "vorname", "nachname"]
    assert ex["output"]["path"] == "db/Einsatz-Oberstufe/Abwesende-Oberstufe.csv"


def test_abwesenheitsliste_template_detects_both_exports(tmp_path):
    from pathlib import Path
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    job = next(x for x in cfg["latex"]["jobs"] if x["name"] == "abwesenheitsliste")
    tex = tmp_path / "tex"
    (tex / "Abwesenheitsliste").mkdir(parents=True)
    (tex / "Abwesenheitsliste" / "Abwesenheitsliste.tex").write_text(
        "\\DTLloaddb[]{Abwesende}{\\MaOdb Abwesende/Abwesende.csv}\n"
        "\\IfFileExists{\\MaOdb Einsatz-Oberstufe/Abwesende-Oberstufe.csv}{\\DTLloaddb[]{A}{\\MaOdb Einsatz-Oberstufe/Abwesende-Oberstufe.csv}}{}\n",
        encoding="utf-8")
    assert {"abwesende", "abwesende_oberstufe"} <= j.job_exports(cfg, job, tmp_path, tex)


def test_default_pipeline_korrekturliste_externe(tmp_path):
    from pathlib import Path
    import pandas as pd
    from mao_cli.exports import ExportPlan, run_exports
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    ds = next(d for d in cfg["datasets"] if d["name"] == "korrekturliste_externe")
    assert "CASE WHEN e.klassenstufe <= 4 THEN 5 ELSE 4 END AS aufgaben" in ds["sql"] and "{{table.extern_teilnahmen_table}}" in ds["sql"]
    job = next(x for x in cfg["latex"]["jobs"] if x["name"] == "korrekturlisten_externe")
    assert job["tex"] == "@tex/Korrekturlisten-Externe/Korrekturlisten-Externe.tex" and job["enabled"] is False
    cfg["exports"] = [e for e in cfg["exports"] if j.export_id(e) == "korrekturliste_externe"]
    df = pd.DataFrame([
        {"tnr": "E2", "nachname": "Zed", "vorname": "Bea", "schulnummer": "01G01", "stufe": 3, "stufengruppe": "3", "stufencode": "03", "aufgaben": 5},
        {"tnr": "E1", "nachname": "Alt", "vorname": "Ana", "schulnummer": "01G02", "stufe": 3, "stufengruppe": "3", "stufencode": "03", "aufgaben": 5},
        {"tnr": "E3", "nachname": "Neu", "vorname": "Tom", "schulnummer": "01G01", "stufe": 5, "stufengruppe": "5", "stufencode": "05", "aufgaben": 4}])
    plan = ExportPlan(tmp_path)
    run_exports({"korrekturliste_externe": df}, cfg, tmp_path, plan)
    names = {str(n).replace("\\", "/").split("/")[-1]: c for n, (c, _, _) in plan.outputs.items()}
    assert [r.split(";")[1] for r in names["Korrekturliste-Extern-Stufe-3.csv"].decode().splitlines()[1:]] == ["Alt", "Zed"]
    macro = names["Tabellen-Korrekturliste-Externe.tex"].decode()
    assert "\\newcommand{\\KorrekturListeExterne}{3/03/5/" in macro and ",5/05/4/" in macro


def test_default_pipeline_urkunden_externe(tmp_path):
    from pathlib import Path
    import pandas as pd
    from mao_cli.exports import ExportPlan, run_exports
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    ds = next(d for d in cfg["datasets"] if d["name"] == "urkunden_externe")
    assert "{{table.schools_table}}" in ds["sql"] and "COALESCE(s.name, e.schulnummer) AS schule" in ds["sql"]
    assert "e.punkte AS punkte" in ds["sql"] and "COALESCE(e.anwesenheit, 1) <> 0" in ds["sql"]
    job = next(x for x in cfg["latex"]["jobs"] if x["name"] == "urkunden_externe")
    assert job["tex"] == "@tex/Urkunden-Externe/Urkunden-Externe.tex" and job["enabled"] is False
    cfg["exports"] = [e for e in cfg["exports"] if j.export_id(e) == "urkunden_externe"]
    df = pd.DataFrame([
        {"tnr": "E2", "vorname": "Bea", "nachname": "Zed", "geschlecht": "w", "schule": "Schule B", "stufe": 4, "punkte": 7},
        {"tnr": "E1", "vorname": "Ana", "nachname": "Alt", "geschlecht": "w", "schule": "Schule A", "stufe": 3, "punkte": pd.NA}])
    df = df.astype({"stufe": "Int64", "punkte": "Int64"})
    plan = ExportPlan(tmp_path)
    run_exports({"urkunden_externe": df}, cfg, tmp_path, plan)
    names = {str(n).replace("\\", "/").split("db/")[-1]: c for n, (c, _, _) in plan.outputs.items()}
    rows = names["Urkunden-Externe/Urkunden-Externe.csv"].decode().splitlines()
    assert rows[0] == "tnr;vorname;nachname;geschlecht;schule;stufe;punkte"
    assert rows[1].startswith("E1;Ana;Alt;w;Schule A;3;") and rows[1].endswith(";") and rows[2].endswith(";4;7")


def test_default_pipeline_korrektoren_hinweise(tmp_path):
    from pathlib import Path
    import pandas as pd
    from mao_cli.exports import ExportPlan, run_exports
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    ds = next(d for d in cfg["datasets"] if d["name"] == "korrektoren_hinweise")
    for part in ("{{table.korrektoren_zuordnung_table}}", "z.mao_nummer DIV 10000 = cj.jahrgang_nr",
                 "(z.mao_nummer DIV 10) MOD 10 = 2", "h.aktiv = 1", "z2.mao_nummer DIV 10000 <= cj.jahrgang_nr", "COUNT(DISTINCT z3.mao_nummer DIV 10000)"):
        assert part in ds["sql"]
    names = {x["name"]: x for x in cfg["latex"]["jobs"]}
    for name in ("korrekturhinweise", "korrekturstatus", "korrekturstreifen"):
        assert names[name]["enabled"] is False
        assert names[name]["tex"].startswith("@tex/") and names[name]["tex"].endswith(".tex")
    cfg["exports"] = [e for e in cfg["exports"] if j.export_id(e) == "korrektoren_hinweise"]
    cols = ["aufgabe", "stufe", "aufgabe_nr", "nachname", "vorname", "geschlecht", "anrede", "hinweis", "anzahl",
            "geschenk", "uebergabe", "uebergabe_sonst", "hertzkinder"]
    df = pd.DataFrame([
        [660522, 5, 2, "Zed", "Bea", "w", "Liebe Frau Zed", None, 2, 1, "Hertzkind", None, "A B (7-1)"],
        [660521, 5, 1, "Alt", "Ana", "m", "Lieber Herr Alt", "Hinweis", 1, 1, "Post", None, None]], columns=cols)
    df = df.astype({"aufgabe": "Int64", "stufe": "Int64", "aufgabe_nr": "Int64", "anzahl": "Int64", "geschenk": "Int64"})
    plan = ExportPlan(tmp_path)
    run_exports({"korrektoren_hinweise": df}, cfg, tmp_path, plan)
    out = {str(n).replace("\\", "/").split("db/")[-1]: c for n, (c, _, _) in plan.outputs.items()}
    rows = out["Korrektoren/Korrektoren-Hinweise.csv"].decode().splitlines()
    assert rows[0] == ";".join(cols)
    assert rows[1].startswith("660521;5;1;Alt;Ana;m;Lieber Herr Alt;Hinweis;1;1;Post;;")
    assert rows[2].startswith("660522;")


def test_geschenk_schedule_comes_from_params(tmp_path):
    from pathlib import Path
    import pytest
    from mao_cli.config import ConfigurationError, load_tables, resolve_table_placeholders
    base = Path(j.__file__).parent / "defaults"
    cfg = load_config(base / "pipeline.yaml")
    tables = load_tables(base / "tables.ini")
    assert cfg["params"]["korrektur_geschenk_bei"] == [1, 2, 4, 6]
    sql = next(d for d in resolve_table_placeholders(cfg, tables)["datasets"] if d["name"] == "korrektoren_hinweise")["sql"]
    assert ") IN (1, 2, 4, 6)" in sql and "{{" not in sql and "AS geschenk" in sql
    cfg["params"]["korrektur_geschenk_bei"] = [3]
    assert ") IN (3)" in next(d for d in resolve_table_placeholders(cfg, tables)["datasets"] if d["name"] == "korrektoren_hinweise")["sql"]
    cfg["params"]["korrektur_geschenk_bei"] = []
    assert ") IN (NULL)" in next(d for d in resolve_table_placeholders(cfg, tables)["datasets"] if d["name"] == "korrektoren_hinweise")["sql"]
    for bad in ("1); DROP TABLE x", [1, "2"], [True], 1.5, None):
        cfg["params"]["korrektur_geschenk_bei"] = bad
        with pytest.raises(ConfigurationError):
            resolve_table_placeholders(cfg, tables)
    del cfg["params"]["korrektur_geschenk_bei"]
    with pytest.raises(ConfigurationError, match="korrektur_geschenk_bei"):
        resolve_table_placeholders(cfg, tables)


def test_default_pipeline_korrektoren_mailmerge_and_ohne_aufgabe(tmp_path):
    from pathlib import Path
    import pandas as pd
    from mao_cli.config import load_tables, resolve_table_placeholders
    from mao_cli.exports import ExportPlan, run_exports
    base = Path(j.__file__).parent / "defaults"
    cfg = load_config(base / "pipeline.yaml")
    sql = {d["name"]: d["sql"] for d in resolve_table_placeholders(cfg, load_tables(base / "tables.ini"))["datasets"]}
    mm, ohne = sql["korrektoren_mailmerge"], sql["korrektoren_ohne_aufgabe"]
    assert "{{" not in mm + ohne and "IN (1, 2, 4, 6)" in mm and "GROUP_CONCAT(z.mao_nummer" in mm and "GROUP BY" not in mm
    assert "(zz.mao_nummer DIV 10) MOD 10 = 2" in mm and "k.email" in mm
    assert "'A{jahrgang}{runde}_{stufe2}_Loesungen_Aufgaben.pdf'" in mm and "'{stufe2}', LPAD(" in mm and "AS datei" in mm
    assert "k.aktiv = 1" in ohne and "a.mao_jahrgang_id = cj.id" in ohne and "NOT EXISTS" in ohne
    assert "z2.mao_nummer DIV 10000 < cj.jahrgang_nr" in ohne
    wanted = {"korrektoren_mailmerge", "korrektoren_ohne_aufgabe"}
    cfg["exports"] = [e for e in cfg["exports"] if j.export_id(e) in wanted]
    mm_cols = ["vorname", "nachname", "geschlecht", "titel", "anrede", "email", "aufgabe", "hinweis", "datei",
               "uebergabe", "uebergabe_sonst", "anzahl", "geschenk"]
    df1 = pd.DataFrame([["Bea", "Zed", "w", "Dr.", "Liebe Frau Dr. Zed", "z@example.org", "660521, 660721", "Hinweis", "A662_05_Loesungen_Aufgaben.pdf", "Post", "", 2, 1],
                        ["Ana", "Alt", "m", "", "Lieber Herr Alt", "a@example.org", "660522", "", "A662_05_Loesungen_Aufgaben.pdf", "Hertzkind", "", 1, 1]], columns=mm_cols)
    df1 = df1.astype({"anzahl": "Int64", "geschenk": "Int64"})
    df2 = pd.DataFrame([["Cy", "Neu", "d", "", "Guten Tag Cy Neu", "c@example.org", 0]],
                       columns=["vorname", "nachname", "geschlecht", "titel", "anrede", "email", "uebernommen"]).astype({"uebernommen": "Int64"})
    plan = ExportPlan(tmp_path)
    run_exports({"korrektoren_mailmerge": df1, "korrektoren_ohne_aufgabe": df2}, cfg, tmp_path, plan)
    out = {str(name).replace("\\", "/"): content for name, (content, _, _) in plan.outputs.items()}
    text = next(v for k, v in out.items() if k.endswith("Korrektoren-Mailmerge.csv"))
    text = text.decode("utf-8") if isinstance(text, bytes) else text
    rows = text.splitlines()
    assert rows[0] == ";".join(mm_cols) and rows[1].startswith("Ana;Alt;m;;Lieber Herr Alt;a@example.org;660522;") and "660521, 660721" in rows[2]
    other = next(v for k, v in out.items() if k.endswith("Korrektoren-Ohne-Aufgabe.csv"))
    other = other.decode("utf-8") if isinstance(other, bytes) else other
    assert other.splitlines()[0] == "vorname;nachname;geschlecht;titel;anrede;email;uebernommen" and "c@example.org;0" in other


def test_datei_pattern_is_configurable_and_restricted():
    from pathlib import Path
    import pytest
    from mao_cli.config import ConfigurationError, load_tables, resolve_table_placeholders
    base = Path(j.__file__).parent / "defaults"
    cfg = load_config(base / "pipeline.yaml")
    tables = load_tables(base / "tables.ini")
    def sql():
        return next(d for d in resolve_table_placeholders(cfg, tables)["datasets"] if d["name"] == "korrektoren_mailmerge")["sql"]
    assert cfg["params"]["korrektur_datei_muster"] == "A{jahrgang}{runde}_{stufe2}_Loesungen_Aufgaben.pdf"
    cfg["params"]["korrektur_datei_muster"] = "MO{jahrgang}{runde}_Loesungen_und_Aufgaben_{stufe_text}_mV.pdf"
    assert "REPLACE(REPLACE(REPLACE(REPLACE(REPLACE('MO{jahrgang}{runde}_Loesungen_und_Aufgaben_{stufe_text}_mV.pdf'," in sql()
    for bad in ("x'; DROP TABLE y; --", "a\\b", "a%b", "x" * 201, "a'b"):
        cfg["params"]["korrektur_datei_muster"] = bad
        with pytest.raises(ConfigurationError):
            resolve_table_placeholders(cfg, tables)


def test_default_pipeline_ergebnisse_externe(tmp_path):
    from pathlib import Path
    import pandas as pd
    from mao_cli.exports import ExportPlan, run_exports
    cfg = load_config(Path(j.__file__).parent / "defaults" / "pipeline.yaml")
    ds = next(d for d in cfg["datasets"] if d["name"] == "urkunden_externe")
    assert "AS initialen" in ds["sql"]
    for job_name in ("ergebnisse_externe", "ergebnisse_externe_anonym"):
        job = next(x for x in cfg["latex"]["jobs"] if x["name"] == job_name)
        assert job["tex"] == "@tex/Ergebnislisten-Externe/Ergebnislisten-Externe.tex" and job["enabled"] is False
    anon = next(x for x in cfg["latex"]["jobs"] if x["name"] == "ergebnisse_externe_anonym")
    assert anon["extra_defs"] == ["\\def\\anonym{1}"]
    cfg["exports"] = [e for e in cfg["exports"] if j.export_id(e).startswith("ergebnisse_externe")]
    df = pd.DataFrame([
        {"tnr": "E1", "vorname": "Ana", "nachname": "Alt", "geschlecht": "w", "schule": "Schule A", "stufe": 3, "punkte": 5, "initialen": "A.A."},
        {"tnr": "E2", "vorname": "Bea", "nachname": "Zed", "geschlecht": "w", "schule": "Schule B", "stufe": 3, "punkte": 9, "initialen": "B.Z."},
        {"tnr": "E3", "vorname": "Cem", "nachname": "Mut", "geschlecht": "m", "schule": "Schule A", "stufe": 2, "punkte": 1, "initialen": "C.M."}])
    plan = ExportPlan(tmp_path)
    run_exports({"urkunden_externe": df}, cfg, tmp_path, plan)
    names = {str(n).replace("\\", "/").split("db/")[-1]: c.decode() for n, (c, _, _) in plan.outputs.items()}
    full = names["Ergebnisse-Externe/Ergebnisse-Externe.csv"].splitlines()
    assert full[0] == "stufe;punkte;vorname;nachname;schule"
    assert [r.split(";")[2] for r in full[1:]] == ["Cem", "Bea", "Ana"]
    anon = names["Ergebnisse-Externe/Ergebnisse-Externe-Anonym.csv"]
    assert anon.splitlines()[0] == "stufe;punkte;initialen;schule"
    assert "Ana" not in anon and "Zed" not in anon and "B.Z." in anon
