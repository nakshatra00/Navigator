# NAVigator

AMFI's NAV and TER data for Indian mutual funds, with peer sets, returns and rankings. The backend is Python (FastAPI) and the website is Vue.

You need **Python 3.12**, **Node.js 22.12 or newer** (it includes npm) and Git. Use Command Prompt (`cmd`) for everything. Steps 1 to 3 are needed once.

## 1. Get the code

```bat
cd /d "%USERPROFILE%"
git clone --single-branch -b main https://github.com/nakshatra00/Navigator.git NAVigator
cd NAVigator
```

If you copy the folder from another PC instead, leave out `.venv`, `frontend\node_modules` and `reports`. They do not work on, or are not needed by, the other PC.

## 2. Bring the data

Close NAVigator on the PC that has the data. Copy these two files from its `data` folder into a folder named `data` here:

- `amfi.sqlite` holds AMFI's NAV and TER data, about 2 GB.
- `workspace.sqlite` holds your peer sets, snapshots and anchor dates. Without it, you start with the copy kept on GitHub.

If a file named `amfi.sqlite-wal` or `workspace.sqlite-wal` is still there and is not 0 KB, copy it too. To download the data from AMFI instead, see [Recreate the database](RECREATE-DATABASE.md).

## 3. Install once

```bat
python -m pip install -r requirements.txt
```

## 4. Run it

Use two windows, both in this folder, and keep both open.

Backend, on port 9000:

```bat
python -m uvicorn main:app --port 9000
```

Frontend, on port 9090. The first run also installs what the website needs, so it takes longer and needs internet:

```bat
npm run serve
```

Open <http://127.0.0.1:9090>. Others on the network use the address with numbers that the second window prints. To stop, press Ctrl+C in each window.

To start both in one window instead, use `npm run start`.

## More

- [Sharing it in the office, updating the data, and a server without internet](README-CMD.md)
- [Download the data from AMFI instead of copying it](RECREATE-DATABASE.md)
- [How the data and calculations work](docs/DATA-NOTES.md)
