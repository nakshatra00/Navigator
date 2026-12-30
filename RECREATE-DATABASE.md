# Recreate the database from AMFI

The code on GitHub does not contain AMFI's NAV and TER data. These steps rebuild it from AMFI's own files on a Windows PC with internet. Everything is for Command Prompt (`cmd`).

## 1. Get the code

```bat
cd /d "%USERPROFILE%"
git clone --single-branch -b main https://github.com/nakshatra00/Navigator.git NAVigator
cd NAVigator
```

`--single-branch` leaves out the ready-made package on the `database` branch.

## 2. Build the database

If another PC already has the data, copy it instead as described in [Bring the data](README.md#2-bring-the-data). Otherwise build it. This needs only Python 3.11 or newer. Nothing else is installed.

```bat
python backend\download_database.py
```

It downloads every NAV file since April 2006, every TER file since January 2018 and the scheme list, then builds `backend\data\amfi.sqlite`. Expect it to take a little over an hour. The result uses about 2.4 GB; allow 5 GB of free space. If the internet drops or AMFI refuses a file, run the same command again: it continues from where it stopped. It has finished when it prints **The database is ready.**

AMFI's files now leave Direct, Regular and the option out of many older funds' names. The earlier full names are kept with the code in `backend\saved-work\fund-names.csv.gz` and are used automatically. If you built the database before that file existed, run `git pull` and then `python download_database.py` once more. It keeps the files it has already downloaded.

## 3. Start NAVigator

Follow [Install once and Run it](README.md#3-install-once): the two install commands, then `uvicorn` for the backend and `npm run serve` for the frontend. Afterwards, **Update Latest** on the Data Update page keeps the data current.

## Peer sets, snapshots and anchor dates

They are not AMFI data, so a copy is kept with the code in `backend\saved-work\workspace.sqlite`. A folder that has no saved work of its own starts from that copy. After that it keeps its own in `backend\data\workspace.sqlite`, and a later `git pull` never changes it.

To put the present ones on GitHub, run this on the PC that has them:

```bat
python backend\save_workspace.py
git add backend/saved-work
git commit -m "Update saved work"
git push
```

To make another folder use the newer copy, run `git pull` there, close NAVigator, rename its `backend\data\workspace.sqlite`, and start again. What was saved only in that folder stays in the renamed file.

## A server without internet

It cannot download from AMFI. Copy the data and the program from a PC that has them, as described in [A server without internet](README-CMD.md#a-server-without-internet).
