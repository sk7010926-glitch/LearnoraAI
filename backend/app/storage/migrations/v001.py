"""Version 1. Keep these statements immutable after release."""

VERSION = 1
APPLICATION_ID = 0x4C524E41  # LRNA

SCHEMA = (
    """CREATE TABLE document (
        id TEXT PRIMARY KEY NOT NULL CHECK(length(id)=36 AND id=lower(id)
            AND substr(id,15,1)='4' AND substr(id,20,1) IN ('8','9','a','b')
            AND substr(id,9,1)='-' AND substr(id,14,1)='-'
            AND substr(id,19,1)='-' AND substr(id,24,1)='-'
            AND length(replace(id,'-',''))=32 AND id NOT GLOB '*[^0-9a-f-]*'),
        version INTEGER NOT NULL CHECK(version>0),
        display_name TEXT NOT NULL CHECK(length(trim(display_name))>0
            AND instr(display_name,'/')=0 AND instr(display_name,char(92))=0
            AND instr(display_name,':')=0 AND instr(display_name,char(0))=0),
        kind TEXT NOT NULL CHECK(kind IN ('pdf','txt')),
        created_utc INTEGER NOT NULL CHECK(created_utc>=0),
        state TEXT NOT NULL CHECK(state IN ('ready','deleting')),
        canonical_text TEXT NOT NULL CHECK(length(trim(canonical_text))>0
            AND instr(canonical_text,char(0))=0 AND instr(canonical_text,char(13))=0)
    ) STRICT""",
    """CREATE TABLE source_unit (
        document_id TEXT NOT NULL REFERENCES document(id) ON DELETE CASCADE,
        ordinal INTEGER NOT NULL CHECK(ordinal>0),
        start_cp INTEGER NOT NULL CHECK(start_cp>=0),
        end_cp INTEGER NOT NULL CHECK(end_cp>=start_cp),
        readable INTEGER NOT NULL CHECK(readable IN (0,1)),
        CHECK(readable=0 OR end_cp>start_cp),
        PRIMARY KEY(document_id,ordinal)
    ) STRICT""",
    "CREATE INDEX document_listing ON document(state,created_utc DESC,id)",
)
