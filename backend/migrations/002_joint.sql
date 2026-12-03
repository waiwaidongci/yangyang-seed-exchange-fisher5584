ALTER TABLE datasets ADD COLUMN withdrawn_at timestamptz;
ALTER TABLE runs ALTER COLUMN dataset_id DROP NOT NULL;
CREATE TABLE run_inputs (
    run_id uuid NOT NULL REFERENCES runs(id),
    dataset_id uuid NOT NULL REFERENCES datasets(id),
    PRIMARY KEY (run_id, dataset_id)
);
CREATE TABLE releases (
    run_id uuid PRIMARY KEY REFERENCES runs(id),
    signed_by uuid NOT NULL REFERENCES users(id),
    snapshot jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX run_inputs_dataset ON run_inputs (dataset_id);
