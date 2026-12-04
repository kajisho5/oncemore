# examples/recital

[`teams-template.xlsx`](teams-template.xlsx) ([download](https://github.com/kajisho5/oncemore/raw/main/examples/recital/teams-template.xlsx))
is the list to fill in for chapters from a list of names (a dance recital or
a concert filmed in one take). It is the same file as
`oncemore chapters --template` and the app's **Save an Excel template** write.

1. Open it in Excel, Numbers or LibreOffice. On the sheet `チーム名`, write
   the teams in column B, one a row, in the order they perform. Put a name
   first (an opening) if the part before the first act should be a chapter
   too. Empty rows are skipped. Save it as .xlsx (or CSV).
2. In the app: select the title holding the recording, then
   **Timeline › Add chapters from a list of names…** →
   **Open Excel / CSV…** and choose the file (or paste the names). Choose
   how acts start (after a pause; or where the same music plays: a file of
   it, or one play of it in this recording at the playhead), press **Find**,
   check where each chapter falls, and press **OK**.
3. On the command line, the same:

```sh
oncemore chapters <project> --names teams-template.xlsx                 # shows the chapters
oncemore chapters <project> --names teams-template.xlsx --write         # puts them and the menu in
oncemore chapters <project> --names teams-template.xlsx --marker-from 12:30 --write   # at a jingle
```

The names become the chapters' names and the buttons of a menu `program`.
When the parts and the names are not as many, nothing is written: the
pauses (or plays) found are listed, to change a setting or the list.
