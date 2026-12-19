# Yapper landing page

Run `npm ci` and `npm run dev` from this directory to preview at http://127.0.0.1:5173. Restart after edits to refresh the prerendered markup and public assets.

Run `npm run build` to generate the static React site in `dist/`. Run `node check.cjs` after building for browser checks with Microsoft Edge. Screenshots go in `.cache/`.

For Vercel, import the repository and set the root directory to `landing` with the Other framework preset. The included vercel.json sets the build command and output directory.

The download and GitHub links are configured in `app.jsx`. Contact and privacy links currently open temporary notices. Confirm web embedding rights for the two desktop fonts before publishing.
