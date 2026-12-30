# NAVigator

AMFI's NAV and TER data for Indian mutual funds, with peer sets, returns and rankings. It has two separate parts, which share no code and talk only through the API:

- `backend` is the data and the API, in Python (FastAPI), on port 9000.
- `frontend` is the website, in Vue, on port 9090.

You need **Python 3.12**, **Node.js 22.12 or newer** (it includes npm) and Git. Use Command Prompt (`cmd`) for everything. Steps 1 to 3 are needed once.

## 1. Get the code

```bat
cd /d "%USERPROFILE%"
git clone --single-branch -b main https://github.com/nakshatra00/Navigator.git NAVigator
cd NAVigator
```

If you copy the folder from another PC instead, leave out `frontend\node_modules` and `reports`.

## 2. Bring the data

Close NAVigator on the PC that has the data. Copy these two files from its `data` folder into a folder named `data` inside `backend` here:

- `amfi.sqlite` holds AMFI's NAV and TER data, about 2 GB.
- `workspace.sqlite` holds your peer sets, snapshots and anchor dates. Without it, you start with the copy kept on GitHub.

If a file named `amfi.sqlite-wal` or `workspace.sqlite-wal` is still there and is not 0 KB, copy it too. A folder that already has `data` beside `backend` keeps working as it is. To download the data from AMFI instead, see [Recreate the database](RECREATE-DATABASE.md).

## 3. Install once

```bat
python -m pip install -r backend\requirements.txt
npm --prefix frontend install
```

After a `git pull`, run both again if the website or the backend does not start: a new version can need a new package.

## 4. Run it

Use two windows, both in the NAVigator folder, and keep both open. Either can be started, stopped or restarted without the other.

Backend:

```bat
python -m uvicorn backend.main:app --port 9000
```

Frontend:

```bat
npm run serve
```

Open <http://127.0.0.1:9090>. Others on the network use the **Network** address that the second window prints. The API page is at <http://127.0.0.1:9000/docs>. To stop, press Ctrl+C in each window.

Each part also runs from its own folder: `python -m uvicorn main:app --port 9000` in `backend`, and `npm run serve` in `frontend`. If the backend is on another computer, run `set BACKEND_URL=http://192.168.1.20:9000` with its address before `npm run serve`, and start that backend with `--host 0.0.0.0`.

## More

- [Sharing it in the office, updating the data, and a server without internet](README-CMD.md)
- [Download the data from AMFI instead of copying it](RECREATE-DATABASE.md)
- [How the data and calculations work](docs/DATA-NOTES.md)
