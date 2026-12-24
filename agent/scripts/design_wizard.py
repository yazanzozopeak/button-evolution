#!/usr/bin/env python3
"""
Button Evolution Design Agent Wizard
------------------------------------
Interactive & non-interactive CLI tool that:
1. Asks the owner structured discovery questions (Arabic or English).
2. Scores and selects the best-fit complete website template from templates/.
3. Pulls (copies) the chosen template into a standalone output folder.
4. Applies customizations (brand name, headline, subtitle, RTL/LTR, accent colors).
5. Integrates custom images (hero, login, card-1..card-6) into assets/images/ and site-config.json.
"""

import argparse
import html
import hashlib
import json
import re
import shutil
import sys
import tempfile
import unicodedata
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = AGENT_DIR.parent
QUESTIONS_PATH = AGENT_DIR / "questions.json"
TEMPLATES_DIR = REPO_ROOT / "templates"

ALL_TEMPLATES = sorted(
    p.name for p in TEMPLATES_DIR.iterdir() if p.is_dir() and p.name[:2].isdigit()
)


def load_questions():
    return json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))


def score_templates(answers, q_data):
    scores = {slug: 0 for slug in ALL_TEMPLATES}
    for q in q_data["questions"]:
        qid = q["id"]
        if q.get("type") != "single_choice" or qid not in answers:
            continue
        ans = answers[qid]
        for opt in q.get("options", []):
            if opt["value"] == ans:
                for slug, weight in opt.get("weights", {}).items():
                    if slug in scores:
                        scores[slug] += weight
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return ranked


def slugify(text):
    # Keep letters, marks and digits of any script, so Arabic names stay distinct.
    kept = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text.lower())
    return "-".join(kept.split()) or "my-website"


MANIFEST_NAME = ".button-evolution-wizard.json"
MANIFEST_VERSION = 1


def absolute_output(path):
    """Resolve neither the requested directory nor its parents through symlinks."""
    path = Path(path).expanduser().absolute()
    if ".." in path.parts:
        raise SystemExit("Output path cannot contain '..'.")
    for part in (path, *path.parents):
        if part.is_symlink():
            raise SystemExit(f"Output path contains a symbolic link: {part}")
    return path


def output_inventory(root):
    inventory = {}
    for path in sorted(root.rglob("*")):
        name = path.relative_to(root).as_posix()
        if name == MANIFEST_NAME:
            continue
        if path.is_symlink():
            raise SystemExit(f"Refusing symbolic link in generated site: {path}")
        if path.is_dir():
            inventory[name] = "directory"
        elif path.is_file():
            digest = hashlib.sha256()
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(65536), b""):
                    digest.update(chunk)
            inventory[name] = "sha256:" + digest.hexdigest()
        else:
            raise SystemExit(f"Refusing unusual file in generated site: {path}")
    return inventory


def write_manifest(root, template_slug):
    manifest = {
        "generator": "button-evolution-design-wizard",
        "version": MANIFEST_VERSION,
        "template": template_slug,
        "files": output_inventory(root),
    }
    (root / MANIFEST_NAME).write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def check_output_dir(out_path, force, images=()):
    """Only replace an unchanged, verifiably generated site, never user folders."""
    out_path = absolute_output(out_path)
    for protected in (REPO_ROOT, Path.cwd().resolve(), Path.home().resolve()):
        if out_path == protected or out_path in protected.parents:
            raise SystemExit(f"Refusing to use {out_path} as output directory.")
    for sources in (TEMPLATES_DIR, REPO_ROOT / "templates-ar", AGENT_DIR, REPO_ROOT / ".git"):
        if out_path == sources or sources in out_path.parents:
            raise SystemExit("Output directory cannot be inside source or Git directories.")
    for image in images:
        path = Path(image).expanduser().resolve()
        if not path.is_file():
            raise SystemExit(f"Image not found: {path}")
        if out_path in path.parents:
            raise SystemExit(f"Image is inside the output directory: {path}")
    if not out_path.exists():
        return
    if not out_path.is_dir():
        raise SystemExit(f"{out_path} is not a directory.")
    if not any(out_path.iterdir()):
        return
    marker = out_path / MANIFEST_NAME
    if not force or marker.is_symlink() or not marker.is_file():
        raise SystemExit(f"{out_path} is not empty. Choose a new --out; --force requires a wizard manifest.")
    try:
        manifest = json.loads(marker.read_text(encoding="utf-8"))
        valid = (
            isinstance(manifest, dict)
            and manifest.get("generator") == "button-evolution-design-wizard"
            and manifest.get("version") == MANIFEST_VERSION
            and manifest.get("template") in ALL_TEMPLATES
            and manifest.get("files") == output_inventory(out_path)
        )
    except (OSError, ValueError, UnicodeError):
        valid = False
    if not valid:
        raise SystemExit(f"{out_path} is not an unchanged wizard output. Choose a new --out.")


def publish_output(staged_site, out_path, force, images):
    """Publish the staged result, retaining the entire previous directory."""
    check_output_dir(out_path, force, images)
    backup = None
    if out_path.exists():
        backup_root = Path(tempfile.mkdtemp(prefix=f".{out_path.name}-backup-", dir=out_path.parent))
        backup = backup_root / "site"
        out_path.rename(backup)
    try:
        staged_site.rename(out_path)
    except BaseException:
        if backup is not None:
            if not out_path.exists() and not out_path.is_symlink():
                backup.rename(out_path)
            else:
                print(f"Previous output preserved at {backup}", file=sys.stderr)
        raise
    if backup is not None:
        print(f"Previous output preserved at {backup}", file=sys.stderr)


def ask_interactive(q_data, lang="ar"):
    answers = {}
    is_ar = lang == "ar"
    print("\n" + "=" * 60)
    print(q_data["title_ar"] if is_ar else q_data["title"])
    print("=" * 60 + "\n")

    for idx, q in enumerate(q_data["questions"], 1):
        prompt = q["question_ar"] if is_ar else q["question_en"]
        print(f"{idx}. {prompt}")
        if q["type"] == "single_choice":
            opts = q["options"]
            for i, opt in enumerate(opts, 1):
                lbl = opt["label_ar"] if is_ar else opt["label_en"]
                print(f"   [{i}] {lbl}")
            while True:
                raw = input("   > ").strip()
                if raw.isdigit() and 1 <= int(raw) <= len(opts):
                    answers[q["id"]] = opts[int(raw) - 1]["value"]
                    break
                print("   Please enter a valid number." if not is_ar else "   الرجاء إدخال رقم صحيح.")
        else:
            raw = input("   > ").strip()
            answers[q["id"]] = raw if raw else q.get("default", "")
        print()
    return answers


def copy_image_to_project(src_path, dest_images_dir, slot_name):
    src = Path(src_path).expanduser().resolve()
    if not src.exists():
        raise FileNotFoundError(f"Image not found: {src}")
    ext = src.suffix.lower() or ".png"
    target_name = f"{slot_name}{ext}"
    dest = dest_images_dir / target_name
    shutil.copy2(src, dest)
    return f"assets/images/{target_name}"


def apply_customizations(
    template_slug,
    out_dir,
    answers,
    hero_image=None,
    login_image=None,
    card_images=None,
    force=False,
):
    if template_slug not in ALL_TEMPLATES:
        raise ValueError(f"Unknown template: {template_slug}")
    src_dir = TEMPLATES_DIR / template_slug
    out_path = absolute_output(out_dir)
    images = [p for p in (hero_image, login_image, *(card_images or [])) if p]
    check_output_dir(out_path, force, images)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{out_path.name}-staging-", dir=out_path.parent) as temporary:
        staged_site = Path(temporary) / "site"
        shutil.copytree(src_dir, staged_site)
        cfg = customize_site(staged_site, answers, hero_image, login_image, card_images)
        write_manifest(staged_site, template_slug)
        publish_output(staged_site, out_path, force, images)
    return out_path, cfg


def customize_site(out_path, answers, hero_image, login_image, card_images):
    cfg_path = out_path / "site-config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    original_brand = cfg.get("brandName", "")
    if answers.get("brand_name"):
        cfg["brandName"] = answers["brand_name"].strip()
    if answers.get("hero_title"):
        cfg["heroTitle"] = answers["hero_title"].strip()
    if answers.get("hero_subtitle"):
        cfg["heroSubtitle"] = answers["hero_subtitle"].strip()
    if answers.get("direction") in ("rtl", "ltr"):
        cfg["dir"] = answers["direction"]
    if answers.get("accent_color"):
        accent = answers["accent_color"].strip()
        if re.match(r"^#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$", accent):
            cfg.setdefault("colors", {})["--accent"] = accent

    images_dir = out_path / "assets" / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    cfg.setdefault("images", {})

    if hero_image:
        cfg["images"]["hero"] = copy_image_to_project(hero_image, images_dir, "hero")
    if login_image:
        cfg["images"]["login"] = copy_image_to_project(login_image, images_dir, "login")
    if card_images:
        for idx, img_path in enumerate(card_images, 1):
            if idx > 6:
                break
            cfg["images"][f"card-{idx}"] = copy_image_to_project(img_path, images_dir, f"card-{idx}")

    cfg_path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Also update <html dir="..."> and <title> directly in HTML files for immediate SSR/static fidelity
    for html_file in out_path.glob("*.html"):
        text = html_file.read_text(encoding="utf-8")
        if cfg["dir"] == "rtl":
            text = text.replace('lang="en" dir="ltr"', 'lang="ar" dir="rtl"')
        if answers.get("brand_name") and original_brand:
            # Swap only the brand: it sits before or after the dash depending on the page.
            new_brand = html.escape(cfg["brandName"])
            text = re.sub(
                r"(<title>)(.*?)(</title>)",
                lambda m: m.group(1)
                + m.group(2).replace(html.escape(original_brand), new_brand)
                + m.group(3),
                text,
                count=1,
            )
        # Remove relative link back to ../index.html for standalone project clarity
        text = re.sub(r'href="../index\.html">All (?:10|30) Templates</a>',
                      'href="cards.html">UI Kit</a>', text)
        html_file.write_text(text, encoding="utf-8")

    return cfg


def main():
    parser = argparse.ArgumentParser(description="Button Evolution Design Agent Wizard")
    parser.add_argument("--lang", choices=["ar", "en"], default="ar", help="Interactive prompt language")
    parser.add_argument("--answers", help="Path to JSON file with pre-filled answers (non-interactive mode)")
    parser.add_argument("--template", choices=ALL_TEMPLATES, help="Override auto-selected template slug")
    parser.add_argument("--out", help="Output directory for the generated website project")
    parser.add_argument("--hero-image", help="Path to custom hero image")
    parser.add_argument("--login-image", help="Path to custom login showcase image")
    parser.add_argument("--card-images", nargs="*", help="Paths to up to 6 custom card images")
    parser.add_argument("--force", action="store_true", help="Replace an unchanged wizard-generated site, preserving the previous directory as a backup")
    args = parser.parse_args()

    q_data = load_questions()
    if args.answers:
        answers = json.loads(Path(args.answers).read_text(encoding="utf-8"))
    else:
        answers = ask_interactive(q_data, lang=args.lang)

    ranked = score_templates(answers, q_data)
    chosen = args.template or ranked[0][0]
    out_dir = args.out or str(REPO_ROOT / "output" / slugify(answers.get("brand_name", chosen)))

    project_path, cfg = apply_customizations(
        template_slug=chosen,
        out_dir=out_dir,
        answers=answers,
        hero_image=args.hero_image,
        login_image=args.login_image,
        card_images=args.card_images,
        force=args.force,
    )

    summary = {
        "selected_template": chosen,
        "top_3_matches": [{"template": s, "score": sc} for s, sc in ranked[:3]],
        "output_directory": str(project_path),
        "applied_config": cfg,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
