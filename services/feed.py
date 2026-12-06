"""Сбор ленты: ранжирование, пагинация и состояние постов для текущего пользователя."""
from datetime import datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import selectinload, joinedload

import config
import models
from services import prefs, social

POST_LOAD = (selectinload(models.Post.author), selectinload(models.Post.likes), selectinload(models.Post.whales),
             selectinload(models.Post.comments), selectinload(models.Post.media_items), selectinload(models.Post.reactions),
             selectinload(models.Post.poll).selectinload(models.Poll.options).selectinload(models.PollOption.votes))


# Feed cards need media and poll choices, not thousands of ORM engagement rows.
CARD_LOAD = (selectinload(models.Post.author), selectinload(models.Post.wall_owner), selectinload(models.Post.media_items),
             selectinload(models.Post.poll).selectinload(models.Poll.options))


def card_summaries(db, posts):
    """Request-local summaries; never cache private content across accounts."""
    ids = list({p.id for p in posts})
    if not ids:
        return
    stats = {pid: {"likes": 0, "whales": 0, "comments": 0, "last": None} for pid in ids}
    from sqlalchemy import select,union_all,literal
    pieces=[select(model.post_id.label('pid'),func.count(model.id).label('n'),literal(key).label('kind')).where(model.post_id.in_(ids)).group_by(model.post_id)
            for key,model in (("likes",models.Like),("whales",models.Whale),("comments",models.Comment))]
    for pid,count,kind in db.execute(union_all(*pieces)):
        stats[pid][kind]=count
    options=[o for post in posts if post.poll for o in post.poll.options]
    if options:
        counts=dict(db.query(models.PollVote.option_id,func.count(models.PollVote.id)).filter(models.PollVote.option_id.in_([o.id for o in options])).group_by(models.PollVote.option_id))
        for option in options:option._card_votes=counts.get(option.id,0)
    # Timestamp first: imported comments can have IDs unrelated to their age.
    ranked = db.query(models.Comment.id.label("id"), func.row_number().over(
        partition_by=models.Comment.post_id,
        order_by=(models.Comment.created_at.desc(), models.Comment.id.desc())).label("position")
    ).filter(models.Comment.post_id.in_(ids)).subquery()
    for comment in db.query(models.Comment).join(ranked, ranked.c.id == models.Comment.id).filter(
            ranked.c.position == 1).options(joinedload(models.Comment.author)):
        stats[comment.post_id]["last"] = comment
    for post in posts:
        post._card_stats = stats[post.id]


def with_loads(q):
    return q.options(*POST_LOAD)


def get_feed(db, user, tab="foryou", page=1):
    """Возвращает (posts, has_more, reasons). reasons — {post_id: «почему рекомендовано»} для вкладки рекомендаций."""
    from services import recommend
    per = config.POSTS_PER_PAGE
    now = datetime.utcnow()
    q = recommend.guests_hidden_filter(recommend.apply_filters(social.visible_posts(db, user), user), user)
    if tab == "following" and user:
        # «Подписки и подписчики»: посты тех, на кого вы подписаны, и тех, кто подписан на вас
        fids = social.following_ids(db, user) | social.follower_ids(db, user) | {user.id}
        tags = [t.tag for t in db.query(models.HashtagFollow.tag).filter_by(user_id=user.id).limit(30)]
        cond = models.Post.user_id.in_(fids)
        from packs.v3.communities import member_ids
        cids = member_ids(db, user)
        if cids:
            from sqlalchemy import or_ as _or
            cond = _or(cond, models.Post.community_id.in_(cids))
        if tags:  # подписки на темы: посты с этими хэштегами тоже попадают в ленту
            from sqlalchemy import or_
            cond = or_(cond, *[models.Post.content.ilike(f"%#{t}%") for t in tags])
        # лайкнутые посты не пропадают, а уходят вниз: сначала всё нелайкнутое по времени, потом лайкнутое
        # (только что лайкнутое не трогаем 30 минут — иначе при подгрузке следующей страницы пост пропал бы из-за сдвига)
        from sqlalchemy import or_ as _or2
        liked = db.query(models.Like.post_id).filter(models.Like.user_id == user.id, _or2(
            models.Like.created_at == None, models.Like.created_at < now - timedelta(minutes=30)))  # noqa: E711
        posts = (q.options(*CARD_LOAD).filter(cond).order_by(models.Post.id.in_(liked).asc(), models.Post.created_at.desc())
                 .offset((page - 1) * per).limit(per * 2 + 1).all())
        posts = recommend.post_filter(db, user, posts)
        return posts[:per], len(posts) > per, {}
    fids = social.following_ids(db, user)
    q = q.filter(~((models.Post.is_repost == True) & ((models.Post.original_comment == "") | (models.Post.original_comment == None))))
    if user and prefs.get(user, "rec_hide_own"):
        q = q.filter(models.Post.user_id != user.id)
    q = q.options(selectinload(models.Post.author))
    pool = q.filter(models.Post.created_at > now - timedelta(days=21)).order_by(models.Post.created_at.desc()).limit(500).all()
    if len(pool) < 40:
        pool = q.order_by(models.Post.created_at.desc()).limit(500).all()
    extra = recommend.extra_candidate_ids(db, user)
    if extra:  # «похожие вкусы» — даже если пост старше трёх недель
        have = {p.id for p in pool}
        pool += [p for p in q.filter(models.Post.id.in_([x for x in extra if x not in have] or [-1])).all()]
    pool = recommend.post_filter(db, user, pool)
    ranked = recommend.rank(db, user, pool, fids)
    chunk = ranked[(page - 1) * per:(page - 1) * per + per + 1]
    show_reasons = user and prefs.get(user, "rec_reasons")
    reasons = {p.id: r for p, _, r in chunk if r and show_reasons}
    posts = [p for p, _, _ in chunk]
    # Hydrate full cards only for the page actually being displayed.
    selected = posts[:per]
    if selected:
        cards = {p.id: p for p in db.query(models.Post).options(*CARD_LOAD).filter(models.Post.id.in_([p.id for p in selected])).all()}
        selected = [cards[p.id] for p in selected if p.id in cards]
    return selected, len(posts) > per, reasons


def post_state(db, user, posts):
    """Множества id для отметок «лайкнул / кит / закладка / репост» и реакции пользователя."""
    ids = [p.id for p in posts if p]
    st = {"liked": set(), "whaled": set(), "bookmarked": set(), "reposted": set(), "my_reactions": {}, "voted": {}}
    if not user or not ids:
        return st
    from sqlalchemy import select,union_all,literal
    pieces=[select(literal(key).label('kind'),model.post_id.label('pid'),literal('').label('value')).where(model.user_id==user.id,model.post_id.in_(ids))
            for key,model in (("liked",models.Like),("whaled",models.Whale),("bookmarked",models.Bookmark))]
    pieces.append(select(literal('my_reactions'),models.Reaction.post_id,models.Reaction.emoji).where(models.Reaction.user_id==user.id,models.Reaction.post_id.in_(ids)))
    for kind,pid,value in db.execute(union_all(*pieces)):
        if kind=='my_reactions':st[kind][pid]=value
        else:st[kind].add(pid)
    st["reposted"] = {r.repost_id for r in db.query(models.Post.repost_id).filter(models.Post.user_id == user.id, models.Post.is_repost == True,
                                                                                  models.Post.repost_id.in_(ids))}
    poll_ids = db.query(models.Poll.id).filter(models.Poll.post_id.in_(ids))
    st["voted"] = {v.poll_id: v.option_id for v in db.query(models.PollVote).filter(models.PollVote.user_id == user.id,
                                                                                     models.PollVote.poll_id.in_(poll_ids))}
    st["hidden_users"] = social.blocked_ids(db, user)
    return st


def originals(db, posts, user=None):
    """Загружает доступные пользователю оригиналы репостов: {repost_id: Post}."""
    ids = {p.repost_id for p in posts if p.is_repost and p.repost_id}
    if not ids:
        return {}
    q = social.visible_posts(db, user, hide_muted=False).options(*CARD_LOAD).filter(models.Post.id.in_(ids))
    return {p.id: p for p in q.all()}


def repost_counts(db, posts):
    ids = [p.id for p in posts]
    if not ids:
        return {}
    rows = db.query(models.Post.repost_id, func.count(models.Post.id)).filter(models.Post.repost_id.in_(ids)).group_by(models.Post.repost_id).all()
    return dict(rows)


def feed_context(db, user, posts, reasons=None):
    orig = originals(db, posts, user)
    all_posts = posts + list(orig.values())
    card_summaries(db, all_posts)
    return {"posts": posts, "st": post_state(db, user, all_posts), "originals": orig,
            "repost_counts": repost_counts(db, all_posts), "reasons": reasons or {}}
