# meertex templates

This repository holds the LaTeX project templates of meertex. A new paper in meertex can start from one of them, so it has the right files in the right layout from the first minute.

| Template | Category | Class | Language |
| --- | --- | --- | --- |
| `ieee-conference` | Conference paper | IEEEtran | en |
| `acm-sigconf` | Conference paper | acmart | en |
| `lipics` | Conference paper | lipics-v2021 (bundled) | en |
| `ceur-workshop` | Workshop paper | ceurart (bundled) | en |
| `dfg-sachbeihilfe` | Proposal (DFG research grant, Sachbeihilfe) | article | en |
| `report-de` | Report | scrartcl | de |

The paper templates share one skeleton. The sections follow the order problem frame, analysis, implementation, evaluation, limitations, discussion and conclusion, then the back matter with data availability, acknowledgements and the use of AI. Each section starts with a comment on its job. Open points are visible in the PDF as a red `[TODO: ...]` from `\todo{}` and a blue `[CITE: ...]` from `\CITE{}`, so nothing unfinished slips into a submission.

## Format

Every top-level folder that holds a `template.toml` is one template. The folder name is the template id and must match `^[a-z0-9][a-z0-9-]{0,63}$`. The ids `empty` and `basic` are reserved. Every file in the folder except `template.toml` is copied into the new project, keeping relative paths. Folders without a `template.toml` (like `tools/`) and top-level files are ignored by the server.

`template.toml`:

```toml
name = "IEEE conference paper"          # required, shown in the list
description = "One or two plain sentences: what it is for and what is inside."
category = "Conference paper"           # groups the list. Use exactly one of: "Conference paper", "Workshop paper", "Proposal", "Report"
classes = ["IEEEtran"]                  # LaTeX class names; the server matches them against a venue's class to preselect
main_file = "main.tex"                  # required, must exist in the folder
language = "en"                          # or "de"
order = 10                               # sort order inside the category, lower first
fill = ["main.tex"]                      # files in which placeholders are replaced
source = "https://..."                   # where bundled class files come from, or the CTAN page of the class
license = "..."                          # licence of the bundled class files, plus "the rest CC0-1.0"
```

## Placeholders

In the files listed in `fill`, the server replaces these placeholders with the values of the new project. The values are LaTeX-escaped.

| Placeholder | Value |
| --- | --- |
| `{{title}}` | The title. "Untitled" when it is empty. |
| `{{author}}` | The author names. May be empty. |
| `{{conference}}` | The venue. May be empty. |
| `{{year}}` | The year of the venue. May be empty. |
| `{{track}}` | The track. May be empty. |

Every line that uses a placeholder must still compile and read well when the value is empty. The templates therefore put `{{conference}}`, `{{year}}` and `{{track}}` only into the `%%` comment header at the top of the main file. Write `{{` followed by one of these names nowhere else, also not in files outside `fill`.

## How meertex picks the repository up

These server settings point meertex at this repository.

- `TEMPLATES_REPO` is the git URL. A private repository takes a token in the URL.
- `TEMPLATES_REF` is the branch or tag, `main` by default.
- `TEMPLATES_DIR` is where the server keeps its clone, `DATA_DIR/templates` by default.
- `TEMPLATES_REFRESH_MINUTES` is how often the server pulls, 60 by default.

The server clones the repository at start and pulls it every hour. A template that is merged into `main` therefore shows up in the new-paper form within an hour, without a deploy of meertex.

## Adding a template

1. Make a top-level folder whose name is the new id.
2. Put the project files into it. Bundle a class file only if it is not in TeX Live, and only if its licence allows redistribution.
3. Write a `template.toml` as above. Name the source and the licence of every bundled class file.
4. List every file that uses placeholders in `fill`.
5. Run the check. It needs Python 3.11 or later and, for `--compile`, a TeX Live with latexmk and biber.

   ```sh
   python3 tools/check.py --compile
   ```

   The check validates every `template.toml` and its files. With `--compile` it builds each template twice, once with sample values for the placeholders and once with every placeholder empty except the title. It prints one line per template and fails if any template fails. Pass template ids to check only those. The same check runs in GitHub Actions on every push and pull request.

6. Leave no build outputs in the folder. The check fails on files such as `main.aux` or `main.pdf`.

## Templates from Overleaf

meertex never fetches templates from Overleaf. Overleaf's terms forbid automated downloading, and gallery templates carry their own licences ("Other (as stated in the work)").

To use an Overleaf template, do it by hand.

1. Open the template in Overleaf.
2. Download the project source as a zip (Menu > Download > Source).
3. Check its licence. Only a licence that allows redistribution lets it into this repository.
4. Turn it into a template.

   ```sh
   python3 tools/from-zip.py template.zip my-template --name "My template" --category "Conference paper"
   ```

   The script makes the folder `my-template` with the files of the zip. It skips system files like `__MACOSX` and `.DS_Store` as well as LaTeX build outputs, and it removes folders that only wrap the whole project. It refuses absolute paths, paths that climb out with `..`, links and an existing folder. It guesses the main file and the class and writes a `template.toml` with `fill = []` and `license = "CHECK BEFORE PUBLISHING"`.

5. Fill in `license`, `source` and `description`, add placeholders and `fill` if you want them, and run the check.

## Licence

The template text is CC0-1.0, see `LICENSE`. Bundled class files keep their own licences, which each `template.toml` names.
