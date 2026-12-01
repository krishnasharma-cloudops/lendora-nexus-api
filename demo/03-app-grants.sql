-- Run as schema owner after creating lendora_app and initializing tables.
GRANT USAGE ON SCHEMA public TO lendora_app;
GRANT SELECT, INSERT ON customers, loans, documents, audit_events TO lendora_app;
GRANT UPDATE (status) ON loans TO lendora_app;
GRANT UPDATE (verified) ON documents TO lendora_app;
-- No DELETE, DDL, or database administrator rights are required by the API.
