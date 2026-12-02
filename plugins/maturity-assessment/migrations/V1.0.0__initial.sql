-- Copyright (c) 2026 CuongKenn & ICTU Team
-- SPDX-License-Identifier: AGPL-3.0-or-later
--
-- Migration V1.0.0 — Schema cho plugin maturity-assessment (HPDI)

CREATE TABLE IF NOT EXISTS maturity_questions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(20) NOT NULL UNIQUE,
    axis VARCHAR(1) NOT NULL CHECK (axis IN ('H', 'P', 'D', 'I')),
    weight NUMERIC(4, 2) NOT NULL DEFAULT 0.25,
    question_text TEXT NOT NULL,
    display_order INTEGER NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS maturity_assessments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    title VARCHAR(255) NOT NULL,
    organization_unit VARCHAR(255),
    assessor_id UUID,
    status VARCHAR(32) NOT NULL DEFAULT 'DRAFT',
    h_score NUMERIC(5, 2) NOT NULL DEFAULT 0,
    p_score NUMERIC(5, 2) NOT NULL DEFAULT 0,
    d_score NUMERIC(5, 2) NOT NULL DEFAULT 0,
    i_score NUMERIC(5, 2) NOT NULL DEFAULT 0,
    overall_score NUMERIC(5, 2) NOT NULL DEFAULT 0,
    maturity_level INTEGER NOT NULL DEFAULT 1,
    summary_notes TEXT,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_maturity_assessments_tenant_created
    ON maturity_assessments (tenant_id, created_at DESC);

CREATE TABLE IF NOT EXISTS maturity_answers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL,
    assessment_id UUID NOT NULL REFERENCES maturity_assessments(id) ON DELETE CASCADE,
    question_code VARCHAR(20) NOT NULL REFERENCES maturity_questions(code) ON DELETE CASCADE,
    score INTEGER NOT NULL CHECK (score BETWEEN 1 AND 5),
    evidence_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_maturity_answers_assessment_question UNIQUE (assessment_id, question_code)
);

CREATE INDEX IF NOT EXISTS idx_maturity_answers_tenant_assessment
    ON maturity_answers (tenant_id, assessment_id);
