# Zad · زاد

Short illustrated lessons, quizzes and games that help children learn their everyday worship, in Arabic and English.

First course: The Book of Purification and Wudu (follows *Ma La Yasa' al-Muslim Jahluh*, pp. 30–48).

This is a static site (no build step). It is served by GitHub Pages from the `main` branch, root folder.
Zad is an independent learning site and is not connected with Zad Academy or Zad TV.

## Checking the pages

`python3 tests/zad_check.py [folder-for-screenshots]` opens every lesson, quiz and game in headless Chromium at phone and desktop sizes, in each language mode, and checks scoring, the offline copy and the install files. It needs Python with Playwright and serves the site on a local port only.
