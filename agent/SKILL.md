---
name: button-evolution-design-agent
description: Interview a project owner, select the best-fit complete 4-page website template from Button Evolution (30 design systems + 100 Evolution buttons), pull it into a standalone project folder, customize branding/colors/RTL/copy, and integrate custom or generated images.
---

# Button Evolution Design Agent Skill

Follow the complete workflow in `agent/AGENT_PROMPT.md` and use `agent/questions.json` and `agent/scripts/design_wizard.py`.

## Quick Execution Steps
1. Read `agent/questions.json` and interview the user (project type, visual mood, light/dark preference, brand name, hero copy, RTL/LTR direction, optional accent color, and image preference).
2. Save the user's structured answers to a JSON file and run:
   ```bash
   python3 agent/scripts/design_wizard.py --answers answers.json --out output/<project-slug>
   ```
   Use a new output folder by default. Pass `--force` only after owner approval for an unchanged site with a valid wizard manifest and file inventory. The old site is retained in a sibling backup. For edited or legacy sites, choose a new output folder; never remove user files.
3. If the user wants custom images generated, generate cohesive images matching the selected template's palette and industry, save them inside `output/<project-slug>/assets/images/`, and reference them in `output/<project-slug>/site-config.json` (or pass `--hero-image`, `--login-image`, `--card-images` directly to `design_wizard.py`).
4. Tailor the domain copy inside `index.html`, `dashboard.html`, `login.html`, and `cards.html` (including full Arabic localization if `dir: "rtl"`).
5. Verify the generated website across desktop and mobile viewports before delivering.
