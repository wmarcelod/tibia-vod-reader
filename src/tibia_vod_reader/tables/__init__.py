"""Tables of one hunt, for analysis, spreadsheets and training: ``tibia-vod tables READING --out FOLDER``.

``hunt.convert`` makes them from readings, ``store`` writes and reads the folder, ``check`` holds the rules, ``share`` takes out what must not
leave, and ``load`` gives arrays for training.  Needs only numpy; Parquet files need pyarrow.  All columns are in ``schema`` and docs/TABLES.md."""
