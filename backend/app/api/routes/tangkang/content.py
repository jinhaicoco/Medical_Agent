from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.schemas import TkFeedbackCreate
from app.api.tangkang_dependencies import TkUserContext, get_tangkang_current_user
from app.db import tangkang


router = APIRouter(tags=["TangKang 内容中心"])


def _page(total: int, items: list, page: int, page_size: int) -> dict:
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/articles")
async def list_tangkang_articles(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    category: Optional[str] = Query(None, max_length=30),
    search: Optional[str] = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    conditions = ["1=1"]
    params: list = []
    if category:
        conditions.append("category=%s")
        params.append(category.strip())
    if search:
        conditions.append("(title LIKE %s OR summary LIKE %s)")
        pattern = f"%{search.strip()}%"
        params.extend([pattern, pattern])
    where = " AND ".join(conditions)
    total_row = await tangkang.fetch_one(
        f"SELECT COUNT(*) AS total FROM v_article_published WHERE {where}",
        tuple(params),
    )
    rows = await tangkang.fetch_all(
        f"""
        SELECT id, title, category, cover_url, summary, author, tags,
               view_count, like_count, favorite_count, published_at
          FROM v_article_published WHERE {where}
         ORDER BY published_at DESC, id DESC LIMIT %s OFFSET %s
        """,
        tuple(params) + (page_size, (page - 1) * page_size),
    )
    return _page(
        int(total_row["total"]) if total_row else 0,
        rows,
        page,
        page_size,
    )


@router.get("/articles/favorites")
async def list_tangkang_favorites(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    total_row = await tangkang.fetch_one(
        "SELECT COUNT(*) AS total FROM tk_article_favorite WHERE user_id=%s AND target_type=1",
        (current_user.id,),
    )
    rows = await tangkang.fetch_all(
        """
        SELECT f.id AS favorite_id, f.created_at AS favorited_at,
               a.id, a.title, a.category, a.cover_url, a.summary, a.author
          FROM tk_article_favorite f
          JOIN tk_article a ON a.id = f.target_id
         WHERE f.user_id=%s AND f.target_type=1 AND a.status=1
         ORDER BY f.created_at DESC LIMIT %s OFFSET %s
        """,
        (current_user.id, page_size, (page - 1) * page_size),
    )
    return _page(
        int(total_row["total"]) if total_row else 0,
        rows,
        page,
        page_size,
    )


@router.get("/articles/{article_id}")
async def get_tangkang_article(
    article_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    article = await tangkang.fetch_one(
        "SELECT * FROM tk_article WHERE id=%s AND status=1",
        (article_id,),
    )
    if article is None:
        raise HTTPException(status_code=404, detail="文章不存在或未发布")
    await tangkang.execute(
        "UPDATE tk_article SET view_count=view_count+1 WHERE id=%s AND status=1",
        (article_id,),
    )
    favorite = await tangkang.fetch_one(
        "SELECT id FROM tk_article_favorite WHERE user_id=%s AND target_type=1 AND target_id=%s",
        (current_user.id, article_id),
    )
    article["view_count"] = int(article["view_count"] or 0) + 1
    article["is_favorite"] = favorite is not None
    return article


@router.post("/articles/{article_id}/favorite")
async def favorite_tangkang_article(
    article_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    if await tangkang.fetch_one(
        "SELECT id FROM tk_article WHERE id=%s AND status=1", (article_id,)
    ) is None:
        raise HTTPException(status_code=404, detail="文章不存在或未发布")
    async with tangkang.connection() as conn:
        try:
            await conn.begin()
            async with conn.cursor() as cursor:
                await cursor.execute(
                    "INSERT IGNORE INTO tk_article_favorite (user_id, target_type, target_id) VALUES (%s, 1, %s)",
                    (current_user.id, article_id),
                )
                inserted = cursor.rowcount == 1
                if inserted:
                    await cursor.execute(
                        "UPDATE tk_article SET favorite_count=favorite_count+1 WHERE id=%s",
                        (article_id,),
                    )
            await conn.commit()
        except Exception:
            await conn.rollback()
            raise
    return {"msg": "已收藏" if inserted else "已收藏过该文章", "created": inserted}


@router.delete("/articles/{article_id}/favorite")
async def unfavorite_tangkang_article(
    article_id: int,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    async with tangkang.connection() as conn:
        try:
            await conn.begin()
            async with conn.cursor() as cursor:
                await cursor.execute(
                    "DELETE FROM tk_article_favorite WHERE user_id=%s AND target_type=1 AND target_id=%s",
                    (current_user.id, article_id),
                )
                removed = cursor.rowcount == 1
                if removed:
                    await cursor.execute(
                        "UPDATE tk_article SET favorite_count=GREATEST(0, favorite_count-1) WHERE id=%s",
                        (article_id,),
                    )
            await conn.commit()
        except Exception:
            await conn.rollback()
            raise
    if not removed:
        raise HTTPException(status_code=404, detail="未收藏该文章")
    return {"msg": "已取消收藏"}


@router.get("/tips/today")
async def tangkang_today_tip(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    # 按日期做加权轮换（同一天固定、跨天变化）；指定 tip_date 的贴士优先。
    # 用 MD5(id + 日期) 生成 0~1 的稳定随机数，避免 MySQL RAND(seed) 多行时的求值不确定性。
    tip = await tangkang.fetch_one(
        """
        SELECT t.id, t.tip_content, t.category
          FROM tk_health_tip t
         WHERE t.status=1
           AND (t.tip_date IS NULL OR t.tip_date = CURDATE())
         ORDER BY (t.tip_date IS NULL) ASC,
                  -LN((CONV(SUBSTR(MD5(CONCAT(t.id, '-', CURDATE())), 1, 8), 16, 10) + 1) / 4294967297)
                      / GREATEST(t.weight, 1) DESC,
                  t.id
         LIMIT 1
        """
    )
    return {"item": tip}


@router.get("/banners")
async def tangkang_banners(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    position: int = Query(1, ge=1, le=3),
):
    rows = await tangkang.fetch_all(
        """
        SELECT id, position, title, image_url, link_type, link_value, sort_no
          FROM tk_banner
         WHERE status=1 AND position=%s
           AND (start_at IS NULL OR start_at <= NOW())
           AND (end_at IS NULL OR end_at >= NOW())
         ORDER BY sort_no, id DESC
        """,
        (position,),
    )
    return {"items": rows}


@router.get("/ai/faq")
async def tangkang_ai_faq(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    rows = await tangkang.fetch_all(
        """
        SELECT id, question, category, hot_score
          FROM tk_ai_faq WHERE status=1
         ORDER BY hot_score DESC, id DESC LIMIT 20
        """
    )
    return {"items": rows}


@router.get("/dictionary/{dict_type}")
async def tangkang_dictionary(
    dict_type: str,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    rows = await tangkang.fetch_all(
        """
        SELECT dict_key, dict_value, sort_no, remark
          FROM tk_sys_dict WHERE dict_type=%s AND status=1
         ORDER BY sort_no, id
        """,
        (dict_type[:50],),
    )
    return {"dict_type": dict_type, "items": rows}


@router.post("/feedback", status_code=201)
async def submit_tangkang_feedback(
    item: TkFeedbackCreate,
    current_user: TkUserContext = Depends(get_tangkang_current_user),
):
    import json

    async with tangkang.connection() as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                """
                INSERT INTO tk_feedback (user_id, feedback_type, content, images, contact, status)
                VALUES (%s, %s, %s, %s, %s, 0)
                """,
                (
                    current_user.id,
                    item.feedback_type,
                    item.content,
                    json.dumps(item.images, ensure_ascii=False) if item.images else None,
                    item.contact,
                ),
            )
            feedback_id = int(cursor.lastrowid)
    return {"msg": "反馈已提交", "id": feedback_id}


@router.get("/feedback")
async def list_tangkang_feedback(
    current_user: TkUserContext = Depends(get_tangkang_current_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    total_row = await tangkang.fetch_one(
        "SELECT COUNT(*) AS total FROM tk_feedback WHERE user_id=%s",
        (current_user.id,),
    )
    rows = await tangkang.fetch_all(
        """
        SELECT id, feedback_type, content, contact, status, reply, replied_at, created_at
          FROM tk_feedback WHERE user_id=%s
         ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s
        """,
        (current_user.id, page_size, (page - 1) * page_size),
    )
    return _page(
        int(total_row["total"]) if total_row else 0,
        rows,
        page,
        page_size,
    )
