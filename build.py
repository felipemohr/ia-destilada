#!/usr/bin/env python3
"""Gera o site estático em dist/ a partir de content/. Só biblioteca padrão, sem rede."""
import argparse
import hashlib
import json
import re
import shutil
import sys
import tempfile
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
GROUPS = ("Modelos", "Agentes e ferramentas", "Pesquisa e ciência", "Infraestrutura",
          "Segurança e alinhamento", "Mercado e governança")
SHELL = ("index.html", "app.css", "app.js", "manifest.webmanifest",
         "icons/icone.svg", "icons/icone-180.png", "icons/icone-192.png",
         "icons/icone-512.png", "icons/icone-mascara-512.png", "icons/fundo.svg", "equipe/LICENCA.txt",
         *(f"equipe/{name}.webp" for name in ("nexus", "tony", "sofia", "clark", "lois")))
SHARE = "preview-agentes.jpg"  # imagem de links compartilhados; só os aplicativos a baixam, por isso fica fora do cache
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def warn(message):
    print(f"Aviso: {message}", file=sys.stderr)


def text(obj, key, optional=False):
    value = obj.get(key)
    if optional and value is None:
        return ""
    if not isinstance(value, str) or (not optional and not value.strip()):
        raise ValueError(f"{key} deve conter texto")
    value = value.strip()
    value.encode("utf-8")  # recusa caracteres inválidos antes de gravar
    return value


def objects(obj, key, optional=False):
    value = obj.get(key, [] if optional else None)
    if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
        raise ValueError(f"{key} deve ser uma lista de objetos")
    return value


def day_of(value, key):
    if not isinstance(value, str) or not DATE.fullmatch(value):
        raise ValueError(f"{key} deve estar no formato AAAA-MM-DD")
    return date.fromisoformat(value)


def instant(obj, key):
    value = text(obj, key)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"{key} precisa de fuso")
    return value, parsed


def safe_url(url):
    """Só http e https absolutos, com host e sem credenciais."""
    if not isinstance(url, str) or re.search(r'[\s\x00-\x1f\x7f<>"\\]', url):
        return False
    try:
        parts = urlsplit(url)
        return (parts.scheme in ("http", "https") and bool(parts.hostname)
                and parts.username is None and parts.password is None and parts.port != 0)
    except ValueError:
        return False


def sources(obj, where, optional=False):
    result = []
    for source in objects(obj, "sources", optional):
        label, url = text(source, "label"), text(source, "url", True)
        if url and not safe_url(url):
            warn(f"{where}: URL descartada, rótulo mantido.")
            url = ""
        result.append({"label": label, "url": url})
    return result


def edition(raw):
    """Valida e devolve somente os campos conhecidos, com o texto intacto."""
    slug = text(raw, "id")
    day_of(slug, "id")
    start, a = instant(raw, "window_start")
    end, b = instant(raw, "window_end")
    if a > b:
        raise ValueError("janela invertida")
    minutes = raw.get("reading_minutes")
    if type(minutes) is not int or not 0 <= minutes <= 10:
        raise ValueError("reading_minutes deve ser inteiro de 0 a 10")
    out = {"id": slug, "title": text(raw, "title"), "window_start": start,
           "window_end": end, "reading_minutes": minutes}
    if note := text(raw, "note", True):
        out["note"] = note
    out["items"] = []
    for number, item in enumerate(objects(raw, "items"), 1):
        try:
            entry = {k: text(item, k) for k in ("title", "category")}
            group = item.get("group")
            names = {g.casefold(): g for g in GROUPS}
            if isinstance(group, str) and group.strip().casefold() in names:
                entry["group"] = names[group.strip().casefold()]
            elif group not in (None, ""):
                warn(f"{slug}, item {number}: group desconhecido, matéria fica sem grupo.")
            day_of(item.get("event_date"), "event_date")
            entry["event_date"] = item["event_date"]
            entry.update({k: text(item, k) for k in ("summary", "significance")})
            if caveat := text(item, "caveat", True):
                entry["caveat"] = caveat
            entry["sources"] = sources(item, f"{slug}, item {number}")
            out["items"].append(entry)
        except ValueError as exc:
            raise ValueError(f"item {number}: {exc}") from exc
    return out


def weekly(raw):
    sunday = day_of(raw.get("week_start"), "week_start")
    if sunday.weekday() != 6:
        raise ValueError("week_start deve ser um domingo")
    out = {"week_start": sunday.isoformat(), "title": text(raw, "title")}
    if intro := text(raw, "intro", True):
        out["intro"] = intro
    out["highlights"] = []
    for number, item in enumerate(objects(raw, "highlights"), 1):
        entry = {"title": text(item, "title"), "text": text(item, "text")}
        days = item.get("days", [])
        if not isinstance(days, list):
            raise ValueError("days deve ser uma lista de datas")
        for value in days:
            if not 0 <= (day_of(value, "days") - sunday).days <= 6:
                raise ValueError(f"destaque {number}: {value} está fora da semana")
        entry["days"] = days
        entry["sources"] = sources(item, f"semana {sunday}, destaque {number}", True)
        out["highlights"].append(entry)
    if not out["highlights"]:
        raise ValueError("highlights não pode ficar vazio")
    return out


def load(path):
    """Lê um JSON e diz se é diária, semanal ou nenhuma das duas (None)."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(raw, dict):
            raise ValueError("esperado um objeto")
        if "week_start" in raw:
            data = weekly(raw)
            return "weekly", data["week_start"], data
        if not DATE.fullmatch(str(raw.get("id", ""))):
            warn(f"{path.name}: id não é uma data AAAA-MM-DD, arquivo ignorado.")
            return None
        data = edition(raw)
        return "editions", data["id"], data
    except ValueError as exc:
        raise ValueError(f"{path.name}: {exc}") from exc


def read_folder(folder, kind):
    found = {}
    for path in sorted(folder.glob("*.json")):
        if (entry := load(path)) is None:
            continue
        got, key, data = entry
        if got != kind:
            raise ValueError(f"{path.name}: arquivo na pasta errada de content/")
        if key in found:
            raise ValueError(f"{path.name}: data repetida ({key})")
        found[key] = data
    return found


def dump(data, pretty=False):
    return json.dumps(data, ensure_ascii=False, allow_nan=False,
                      indent=2 if pretty else None,
                      separators=None if pretty else (",", ":")) + "\n"


def import_folders(folders, content):
    """Valida tudo antes de copiar. Nunca apaga edições que já estão em content/."""
    pending = []
    seen = set()
    for folder in folders:
        if not folder.is_dir():
            raise ValueError(f"pasta inexistente: {folder}")
        for path in sorted(folder.glob("*.json")):
            if entry := load(path):
                if entry[:2] in seen:
                    raise ValueError(f"{path.name}: data repetida ({entry[1]})")
                seen.add(entry[:2])
                pending.append(entry)
    changed = 0
    for kind, key, data in pending:
        target = content / kind / f"{key}.json"
        body = dump(data, pretty=True)
        if not target.exists() or target.read_text(encoding="utf-8") != body:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8")
            changed += 1
    print(f"Importação: {len(pending)} arquivos lidos, {changed} novos ou alterados.")


def slugs(items):
    """Identificador curto e estável: vem da primeira fonte, não da posição."""
    used = {}
    for item in items:
        seed = next((s["url"] for s in item["sources"] if s["url"]), item["title"])
        base = hashlib.sha1(unicodedata.normalize("NFC", seed).encode()).hexdigest()[:8]
        used[base] = used.get(base, 0) + 1
        yield base if used[base] == 1 else f"{base}-{used[base]}"


def hashed(out, stem, data):
    body = dump(data).encode()
    name = f"data/{stem}.{hashlib.sha256(body).hexdigest()[:10]}.json"
    (out / name).write_bytes(body)
    return name


def build(content, out):
    editions = read_folder(content / "editions", "editions")
    weeks = read_folder(content / "weekly", "weekly") if (content / "weekly").is_dir() else {}
    if out.exists() and any(out.iterdir()) and not (out / "data/index.json").is_file():
        raise ValueError(f"a saída {out} existe e não parece ter sido gerada por este programa")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".dist-", dir=out.parent))
    try:
        tmp.chmod(0o755)
        (tmp / "data").mkdir()
        for name in (*SHELL, SHARE):
            (tmp / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(ROOT / "src" / name, tmp / name)
        months, days = {}, []
        for key in sorted(editions):
            # note é apuração interna: fica no acervo (content/), nunca nos dados do site.
            data = {k: v for k, v in editions[key].items() if k != "note"}
            data["items"] = [{"k": k, **item} for k, item in zip(slugs(data["items"]), data["items"])]
            months.setdefault(key[:7], []).append(data)
            days.append({"d": key, "n": len(data["items"]),
                         "g": [GROUPS.index(i["group"]) if "group" in i else len(GROUPS) for i in data["items"]]})
        index = {
            "groups": GROUPS,
            "days": days,
            "months": {m: hashed(tmp, m, v) for m, v in months.items()},
            "weeks": {w: hashed(tmp, f"semana-{w}", v) for w, v in sorted(weeks.items())},
        }
        (tmp / "data/index.json").write_text(dump(index), encoding="utf-8")
        digest = hashlib.sha256()
        for path in sorted(p for p in tmp.rglob("*") if p.is_file()):
            digest.update(path.relative_to(tmp).as_posix().encode() + path.read_bytes())
        worker = (ROOT / "src/sw.js").read_text(encoding="utf-8")
        digest.update(worker.encode())
        latest = index["months"][max(months)] if months else None
        worker = (worker.replace("__VERSION__", digest.hexdigest()[:12])
                  .replace("__SHELL__", json.dumps(["./", *SHELL]))
                  .replace("__DATA__", json.dumps(["data/index.json", *([latest] if latest else [])])))
        (tmp / "sw.js").write_text(worker, encoding="utf-8")
        if out.exists():
            shutil.rmtree(out)
        tmp.rename(out)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)
    print(f"Site gerado em {out}: {len(days)} edições, {len(months)} meses, {len(weeks)} resumos semanais.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--import", dest="folders", type=Path, nargs="+", metavar="PASTA",
                        help="copia para content/ os JSONs revisados (diárias e resumos) antes de gerar")
    parser.add_argument("--content", type=Path, default=ROOT / "content")
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    try:
        if args.folders:
            import_folders(args.folders, args.content)
        build(args.content, args.out.resolve())
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Erro: {exc}\n")


if __name__ == "__main__":
    main()
