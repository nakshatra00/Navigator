# Sharing NAVigator in the office

To install and start it, follow the [README](README.md).

## A ready package with nothing to install

The `database` branch of this private repository holds everything in one download: the app, AMFI's data, Python and Node. Nothing has to be installed except Git, on the PC that downloads. It needs 64-bit Windows and about 4 GB free. A package made before 28 December 2026 uses port 8081 instead of 9090. Paste these into Command Prompt (`cmd`), one block at a time.

**1. Download**, on a PC with internet. Git may ask you to sign in to GitHub.

```bat
cd /d "%USERPROFILE%"
git clone --depth 1 -b database https://github.com/nakshatra00/Navigator.git NAVigator-Download
cd NAVigator-Download
.\unpack.cmd
```

`unpack.cmd` joins the parts into `NAVigator.zip`, checks it and extracts the `NAVigator-Server` folder.

**2. Only for a server without internet:** copy `NAVigator.zip` to the shared drive, then to a folder on the server's own drive, beside the earlier NAVigator folder and not over it. On the server, open that folder in Command Prompt and extract it:

```bat
tar -xf NAVigator.zip
```

If `tar` is not recognised, right-click the zip and choose **Extract All**.

**3. Set up**, once, from the folder that holds `NAVigator-Server...`. Close any earlier NAVigator on that computer first.

```bat
cd NAVigator-Server*
".\1 Set up NAVigator.cmd"
```

It asks for the NAVigator folder used on that computer until now. Paste its path and press Enter: peer sets, snapshots and anchor dates are copied from there, and that folder is only read. If there is none, just press Enter to start with the peer sets saved in the download.

**4. Start**, every time, from the same folder. Keep the window open; it prints the addresses to use.

```bat
".\2 Start NAVigator.cmd"
```

To check from another PC that it can reach the server, run this there with the server's name or address. `HTTP/1.1 200 OK` means it can. If it cannot connect while NAVigator is running, ask IT to allow incoming TCP port 9090 on the server from office PCs only.

```bat
curl -I http://SERVER:9090/
```

**5. Update the data later.** With internet, click **Update Latest** on Data Update. Without it, use the update button described under Updating data. There is no need to download from GitHub again for new data. For a new version of the app, repeat all steps with a new download folder name, and give the present folder in step 3.

## Sharing it

Keep both windows open while colleagues use the site.

Open [Data Update](http://127.0.0.1:9090/updates) on the laptop. Share the printed address matching the laptop's office network adapter, for example `http://192.168.1.20:9090/updates`. Localhost works only on the host laptop. Check the address again after changing networks.

Everyone who can reach this site can modify shared data without a login. Use only on a trusted office network. Keep the laptop awake. If colleagues cannot connect, check that both windows are running and that office policy allows inbound TCP 9090 from colleague devices. Do not expose the port to the internet. For laptop-only use, run `set NAVDB_LOCAL_ONLY=1` in the second window before `npm run serve`. Press Ctrl+C in each window after updates finish to stop.

## API page

While the backend runs, open <http://127.0.0.1:9000/docs> on the same computer. It lists every call with an example. Open one, click **Try it out**, then **Execute**. Calls marked **changes data** act on the real data at once. The page works without internet.

To open it from other computers too, start the backend like this, from the NAVigator folder, and use this computer's address, for example `http://192.168.1.20:9000/docs`. The firewall must allow port 9000 as well as 9090. There is no login, so anyone who can open the page can change the data.

```bat
python -m uvicorn backend.main:app --host 0.0.0.0 --port 9000
```

## Updating data

- Click **Update Latest** to refresh the last 14 calendar days through today in India. Keep the laptop connected until the update finishes. If a source fails, the other can still succeed. Use **Retry NAV** or **Retry TER** in the history.
- If the server has no internet, open Data Update at the office address on a Windows PC that has internet, and click **Save the update button**. Double-click the saved **Update NAVigator** file whenever you want new data. It downloads from AMFI and updates the server, using only Command Prompt and the `curl` that comes with Windows. Save it again if the server's address changes.
- To update by hand, use the AMFI links on the page. **Direct file** already covers the dates needed; **AMFI website** opens AMFI's own page, where you choose them yourself. Save the files, then drop them all into the upload box together: NAV, TER and scheme list files are recognised from their contents, up to 64 MB each. If one file is wrong, nothing is loaded. Values already held are skipped, and TER names that cannot be matched are listed under Data quality.
- **Complete to** is the last day for which at least 90% as many values were published as on the busiest day of the past month. It stays on the last business day over weekends and holidays, and comparisons open on it. Some funds can be newer or older. Check the last ten runs on the page and the JSON reports in `reports/manual_updates`, beside the `data` folder. **Refresh** in the header reloads data without downloading from AMFI.
- An update always reaches back to the newest date held, so missed weeks fill in on their own. To fetch particular dates again, run `cd backend` and then `python -m navdb update --start 2026-11-01 --end 2026-11-30`. Use at most 90 days per run.
- Only one update runs at once. If a crash leaves a lock, stop both windows, confirm no update command is active, then delete `data/manual_update.lock` and `data/amfi.lock` before restarting.

## A server without internet

It needs the same Python 3.12 and Node.js as the PC you prepare it on. On a PC with internet where NAVigator already runs, save the backend's packages in the NAVigator folder:

```bat
python -m pip download -r backend\requirements.txt -d packages
```

Close NAVigator and copy the whole folder, with `packages`, `frontend\node_modules` and the data, to a drive on the server itself. To keep the server's own peer sets, replace the copied `workspace.sqlite` with the one from the server's earlier `data` folder. On the server, in the new folder, run this once:

```bat
python -m pip install --no-index --find-links packages -r backend\requirements.txt
```

Then start both parts as in the [README](README.md#4-run-it).

## Backup

Close NAVigator, then copy `amfi.sqlite` and `workspace.sqlite` from the `data` folder, with any matching `-wal` file that is not 0 KB. `workspace.sqlite` is the one that cannot be downloaded again.
