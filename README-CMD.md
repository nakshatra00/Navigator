# NAVigator on a Windows office laptop

## First setup

1. Copy the **entire NAV-Office folder** onto the laptop's local drive. Keep the original as a backup. The databases total about 2 GB. The source ZIP does not contain your data.
2. Use 64-bit **Python 3.12** and **Node.js 22.12+ with npm**. Open the folder containing `package.json` in File Explorer, type `cmd` in the address bar and press Enter. Check `python --version` and `npm --version`.
3. Run `npm run setup` once. The transfer includes the built website and Windows Python packages under `reports/office-wheels`. Setup creates a local environment, checks SQLite integrity, compares NAV, TER and peer counts, and verifies archived report hashes. Wait for **Setup complete**. If the copy fails verification, copy the original transfer again into a fresh folder.

## Daily use

Run these from the same project folder. Keep both windows open while colleagues use the site.

| Window | Command | What it does |
| --- | --- | --- |
| First | `npm run backend` | Starts the database API on the laptop at port 8766. |
| Second | `npm run serve` | Starts the shared website on port 5174 and prints the addresses. |
| Optional third | `npm run update` | Runs the same AMFI download as **Update Latest**. |

Open [Data Update](http://127.0.0.1:5174/#updates) on the laptop. Share the printed address matching the laptop's office network adapter, for example `http://192.168.1.20:5174/#updates`. Localhost works only on the host laptop. Check the address again after changing networks.

Everyone who can reach this site can modify shared data without a login. Use only on a trusted office network. Keep the laptop awake. If colleagues cannot connect, check that both windows are running and that office policy allows inbound TCP 5174 from colleague devices. Do not expose the port to the internet. For laptop-only use, set `set NAVDB_LOCAL_ONLY=1` before starting the second window. Press Ctrl+C in each window after updates finish to stop.

## Updating data

- Click **Update Latest** to refresh the last 14 calendar days through today in India. Keep the laptop connected until the update finishes. If a source fails, the other can still succeed. Use **Retry NAV** or **Retry TER** in the history.
- If the server has no internet, open Data Update at the office address on a Windows PC that has internet, and click **Save the update button**. Double-click the saved **Update NAVigator** file whenever you want new data. It downloads from AMFI and updates the server. Save it again if the server's address changes.
- To update by hand, use the AMFI links on the page. **Direct file** already covers the dates needed; **AMFI website** opens AMFI's own page, where you choose them yourself. Save the files, then drop them all into the upload box together: NAV, TER and scheme list files are recognised from their contents, up to 64 MB each. If one file is wrong, nothing is loaded. Values already held are skipped, and TER names that cannot be matched are listed under Data quality.
- **Complete to** is the last day for which at least 90% as many values were published as on the busiest day of the past month. It stays on the last business day over weekends and holidays, and comparisons open on it. Some funds can be newer or older. Check the last ten runs on the page and the JSON reports in `reports/manual_updates`. **Refresh** in the header reloads data without downloading from AMFI.
- An update always reaches back to the newest date held, so missed weeks fill in on their own. To fetch particular dates again, run `set PYTHONPATH=src` and then `.venv\\Scripts\\python.exe -m navdb update --start 2026-11-01 --end 2026-11-30`. Use at most 90 days per run.
- Only one update runs at once. If a crash leaves a lock, stop both windows, confirm no update command is active, then delete `data/manual_update.lock` and `data/amfi.lock` before restarting.

## Moving again or making a backup

After updates finish, run `npm run transfer`. Wait for **Ready to copy** and use the new folder in `reports`. Allow at least 7 GB of free space for the current dataset. The transfer includes source reports, peer sets and the built frontend. Keep it private. Repeat the first setup on the destination before making changes.
