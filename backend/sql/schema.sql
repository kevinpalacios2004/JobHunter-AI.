-- Esquema PostgreSQL de JobHunter AI (generado desde app/db/models.py).
-- La app lo crea sola al arrancar; este archivo sirve como referencia o para crearlo a mano en Neon.

CREATE TABLE email_events (
	id SERIAL NOT NULL, 
	message_id VARCHAR(500) NOT NULL, 
	sender VARCHAR(300) NOT NULL, 
	subject VARCHAR(500) NOT NULL, 
	category VARCHAR(30) NOT NULL, 
	received_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (message_id)
);

CREATE INDEX ix_email_events_category ON email_events (category);

CREATE TABLE jobs (
	id SERIAL NOT NULL, 
	source VARCHAR(40) NOT NULL, 
	external_id VARCHAR(200), 
	url VARCHAR(1000) NOT NULL, 
	fingerprint VARCHAR(64) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	company VARCHAR(200) NOT NULL, 
	location VARCHAR(200), 
	modality VARCHAR(40), 
	salary_text VARCHAR(200), 
	salary_min FLOAT, 
	salary_max FLOAT, 
	description TEXT, 
	posted_at TIMESTAMP WITH TIME ZONE, 
	found_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	is_target_company BOOLEAN NOT NULL, 
	heuristic_score INTEGER NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (url)
);

CREATE INDEX ix_jobs_company ON jobs (company);
CREATE INDEX ix_jobs_status ON jobs (status);
CREATE UNIQUE INDEX ix_jobs_fingerprint ON jobs (fingerprint);
CREATE INDEX ix_jobs_source ON jobs (source);
CREATE INDEX ix_jobs_found_at ON jobs (found_at);

CREATE TABLE preferences (
	id SERIAL NOT NULL, 
	kind VARCHAR(20) NOT NULL, 
	value VARCHAR(200) NOT NULL, 
	weight FLOAT NOT NULL, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (kind, value)
);


CREATE TABLE search_runs (
	id SERIAL NOT NULL, 
	source VARCHAR(40) NOT NULL, 
	started_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	finished_at TIMESTAMP WITH TIME ZONE, 
	found INTEGER NOT NULL, 
	"new" INTEGER NOT NULL, 
	error TEXT, 
	PRIMARY KEY (id)
);


CREATE TABLE applications (
	id SERIAL NOT NULL, 
	job_id INTEGER NOT NULL, 
	status VARCHAR(30) NOT NULL, 
	documents JSON NOT NULL, 
	notes TEXT, 
	authorized_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	submitted_at TIMESTAMP WITH TIME ZONE, 
	updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(job_id) REFERENCES jobs (id) ON DELETE CASCADE
);

CREATE INDEX ix_applications_job_id ON applications (job_id);
CREATE INDEX ix_applications_status ON applications (status);

CREATE TABLE feedback_events (
	id SERIAL NOT NULL, 
	job_id INTEGER NOT NULL, 
	action VARCHAR(20) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(job_id) REFERENCES jobs (id) ON DELETE CASCADE
);

CREATE INDEX ix_feedback_events_job_id ON feedback_events (job_id);

CREATE TABLE job_analyses (
	id SERIAL NOT NULL, 
	job_id INTEGER NOT NULL, 
	score INTEGER NOT NULL, 
	track VARCHAR(40) NOT NULL, 
	requirements JSON NOT NULL, 
	skills JSON NOT NULL, 
	experience VARCHAR(300), 
	strengths JSON NOT NULL, 
	weaknesses JSON NOT NULL, 
	missing_keywords JSON NOT NULL, 
	recommendations JSON NOT NULL, 
	engine VARCHAR(60) NOT NULL, 
	created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (job_id), 
	FOREIGN KEY(job_id) REFERENCES jobs (id) ON DELETE CASCADE
);

CREATE INDEX ix_job_analyses_score ON job_analyses (score);


-- Archivos privados (hoja de vida base). No se guardan en el repo público.
CREATE TABLE IF NOT EXISTS stored_files (
    key VARCHAR(50) PRIMARY KEY,
    filename VARCHAR(200) NOT NULL,
    content BYTEA NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Preferencias cambiadas desde Telegram (búsquedas extra, puntaje mínimo).
CREATE TABLE IF NOT EXISTS user_settings (
    key VARCHAR(50) PRIMARY KEY,
    value JSON NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
