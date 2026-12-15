# guides.yml

`guides.yml` lists guides for your agents, such as a design system or a testing guide, each with its starter files.
When you set up, `mand init` offers the guides in the `guides.yml` of the pack you start from. Your folder's
`guides.yml` is kept with your rules, and nothing reads it yet. How a guide reaches your agents is on
[Your team's machines](../../getting-started/your-teams-machines.md#guides-for-your-agents).

## Change it in the app

Settings > Company > Guides holds each guide your file lists: its name, title and description. Add a guide there,
change one, or take one off your list with Remove. A new guide starts with one starter file to fill in,
`guides/<name>.md`.

Change one field there, and the app shows the lines it changes, then opens the pull request. It waits for the owner's
go, as every file in `.mandately/` does.

Settings > Files changes a guide's starter files: each one's text runs over many lines.

## Settings

Each setting below has the name and the help the app shows on its field. They are read from the file's
schema, `src/mandately/admin/schemas/guides.yml.json`, when these docs are built.

<!-- settings: guides.yml -->

## The default

<!-- pack: guides.yml -->
