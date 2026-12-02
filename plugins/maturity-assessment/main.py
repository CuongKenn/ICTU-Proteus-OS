# Copyright (c) 2026 CuongKenn & ICTU Team
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Dynamic FastAPI Router cho plugin maturity-assessment (HPDI).

from __future__ import annotations

import re
import uuid
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domain.entities import TenantContext
from app.entrypoints.dependencies import (
    get_current_tenant_context,
    get_db_readonly,
    get_db_transactional,
)

from .scoring import AXIS_DEFINITIONS, DEFAULT_HPDI_QUESTIONS, calculate_hpdi_radar

_SCHEMA_RE = re.compile(r"^tenant_[0-9a-f_]+$")


class AnswerInput(BaseModel):
    question_code: str = Field(..., min_length=2, max_length=20)
    score: int = Field(..., ge=1, le=5)
    evidence_note: str | None = None


class ScorePreviewRequest(BaseModel):
    answers: list[AnswerInput] = Field(default_factory=list)


class CreateAssessmentRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    organization_unit: str | None = None
    summary_notes: str | None = None


class SubmitAnswersRequest(BaseModel):
    answers: list[AnswerInput] = Field(..., min_length=1)


def _tenant_schema(ctx: TenantContext) -> str:
    schema = f"tenant_{ctx.tenant_id}".replace("-", "_")
    if not _SCHEMA_RE.match(schema):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant schema không hợp lệ.",
        )
    return schema


def build_router() -> APIRouter:
    router = APIRouter(
        prefix="/api/v1/plugins/maturity-assessment",
        tags=["Maturity Assessment (HPDI)"],
    )

    @router.get("/questions", summary="Danh sách 20 câu hỏi HPDI theo 4 trục")
    async def list_questions(
        ctx: TenantContext = Depends(get_current_tenant_context),
    ) -> dict[str, Any]:
        return {
            "axes": list(AXIS_DEFINITIONS.values()),
            "questions": DEFAULT_HPDI_QUESTIONS,
        }

    @router.post("/score/preview", summary="Tính thử điểm HPDI & dữ liệu biểu đồ Radar")
    async def preview_score(
        body: ScorePreviewRequest,
        ctx: TenantContext = Depends(get_current_tenant_context),
    ) -> dict[str, Any]:
        try:
            return calculate_hpdi_radar([a.model_dump() for a in body.answers])
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc

    @router.get("/assessments", summary="Danh sách kỳ đánh giá HPDI của tenant")
    async def list_assessments(
        ctx: TenantContext = Depends(get_current_tenant_context),
        db: AsyncSession = Depends(get_db_readonly),
    ) -> list[dict[str, Any]]:
        schema = _tenant_schema(ctx)
        res = await db.execute(
            text(
                f"SELECT id, tenant_id, title, organization_unit, status, "
                f"h_score, p_score, d_score, i_score, overall_score, "
                f"maturity_level, summary_notes, created_at "
                f'FROM "{schema}"."maturity_assessments" '
                f"WHERE tenant_id = :tid ORDER BY created_at DESC LIMIT 50"
            ),
            {"tid": ctx.tenant_id},
        )
        return [dict(r) for r in res.mappings().all()]

    @router.post(
        "/assessments",
        status_code=status.HTTP_201_CREATED,
        summary="Tạo kỳ đánh giá độ chín số HPDI mới",
    )
    async def create_assessment(
        body: CreateAssessmentRequest,
        ctx: TenantContext = Depends(get_current_tenant_context),
        db: AsyncSession = Depends(get_db_transactional),
    ) -> dict[str, Any]:
        schema = _tenant_schema(ctx)
        new_id = uuid.uuid4()
        res = await db.execute(
            text(
                f'INSERT INTO "{schema}"."maturity_assessments" '
                f"(id, tenant_id, title, organization_unit, assessor_id, status, summary_notes) "
                f"VALUES (:id, :tid, :title, :org, :uid, 'DRAFT', :notes) RETURNING *"
            ),
            {
                "id": new_id,
                "tid": ctx.tenant_id,
                "title": body.title.strip(),
                "org": body.organization_unit,
                "uid": ctx.user_id,
                "notes": body.summary_notes,
            },
        )
        row = res.mappings().first()
        return dict(row) if row else {"id": str(new_id), "title": body.title}

    @router.post(
        "/assessments/{assessment_id}/answers",
        summary="Lưu câu trả lời và tự động tính điểm 4 trục H-P-D-I",
    )
    async def submit_answers(
        assessment_id: uuid.UUID,
        body: SubmitAnswersRequest,
        ctx: TenantContext = Depends(get_current_tenant_context),
        db: AsyncSession = Depends(get_db_transactional),
    ) -> dict[str, Any]:
        schema = _tenant_schema(ctx)
        check = await db.execute(
            text(
                f'SELECT id FROM "{schema}"."maturity_assessments" '
                f"WHERE id = :aid AND tenant_id = :tid"
            ),
            {"aid": assessment_id, "tid": ctx.tenant_id},
        )
        if check.first() is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy kỳ đánh giá HPDI.",
            )

        for ans in body.answers:
            code = ans.question_code.strip().upper()
            await db.execute(
                text(
                    f'INSERT INTO "{schema}"."maturity_answers" '
                    f"(id, tenant_id, assessment_id, question_code, score, evidence_note) "
                    f"VALUES (:id, :tid, :aid, :code, :score, :note) "
                    f"ON CONFLICT (assessment_id, question_code) DO UPDATE "
                    f"SET score = EXCLUDED.score, evidence_note = EXCLUDED.evidence_note, "
                    f"updated_at = NOW()"
                ),
                {
                    "id": uuid.uuid4(),
                    "tid": ctx.tenant_id,
                    "aid": assessment_id,
                    "code": code,
                    "score": ans.score,
                    "note": ans.evidence_note,
                },
            )

        ans_res = await db.execute(
            text(
                f'SELECT question_code, score FROM "{schema}"."maturity_answers" '
                f"WHERE assessment_id = :aid AND tenant_id = :tid"
            ),
            {"aid": assessment_id, "tid": ctx.tenant_id},
        )
        all_answers = [
            {"question_code": r[0], "score": int(r[1])} for r in ans_res.all()
        ]
        try:
            computed = calculate_hpdi_radar(all_answers)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
            ) from exc

        s100 = computed["axis_scores_100"]
        await db.execute(
            text(
                f'UPDATE "{schema}"."maturity_assessments" SET '
                f"h_score = :h, p_score = :p, d_score = :d, i_score = :i, "
                f"overall_score = :overall, maturity_level = :lvl, "
                f"status = 'COMPLETED', completed_at = NOW(), updated_at = NOW() "
                f"WHERE id = :aid AND tenant_id = :tid"
            ),
            {
                "h": s100["H"],
                "p": s100["P"],
                "d": s100["D"],
                "i": s100["I"],
                "overall": computed["overall_score_100"],
                "lvl": computed["maturity_level"],
                "aid": assessment_id,
                "tid": ctx.tenant_id,
            },
        )
        return {"assessment_id": str(assessment_id), **computed}

    @router.get(
        "/assessments/{assessment_id}/radar",
        summary="Lấy dữ liệu biểu đồ Radar 4 trục H-P-D-I cho 1 kỳ đánh giá",
    )
    async def get_assessment_radar(
        assessment_id: uuid.UUID,
        ctx: TenantContext = Depends(get_current_tenant_context),
        db: AsyncSession = Depends(get_db_readonly),
    ) -> dict[str, Any]:
        schema = _tenant_schema(ctx)
        meta_res = await db.execute(
            text(
                f"SELECT id, title, organization_unit, status "
                f'FROM "{schema}"."maturity_assessments" '
                f"WHERE id = :aid AND tenant_id = :tid"
            ),
            {"aid": assessment_id, "tid": ctx.tenant_id},
        )
        meta = meta_res.mappings().first()
        if meta is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy kỳ đánh giá HPDI.",
            )

        ans_res = await db.execute(
            text(
                f'SELECT question_code, score FROM "{schema}"."maturity_answers" '
                f"WHERE assessment_id = :aid AND tenant_id = :tid"
            ),
            {"aid": assessment_id, "tid": ctx.tenant_id},
        )
        rows = [{"question_code": r[0], "score": int(r[1])} for r in ans_res.all()]
        computed = calculate_hpdi_radar(rows)
        return {
            "assessment": dict(meta),
            **computed,
        }

    return router


def register_plugin(app: FastAPI) -> None:
    """Đăng ký router plugin maturity-assessment vào Core FastAPI."""
    app.include_router(build_router())
