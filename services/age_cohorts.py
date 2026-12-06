"""Optional adult cohort affinity, never a substitute for verification or a public age label."""
from datetime import date
from services import prefs


def adult_group(user,day=None):
    if not user or not prefs.get(user,'age_affinity') or getattr(user,'age_check_requested',False):return None
    try:
        born=date.fromisoformat(user.private_birth_date or '')
        now=day or date.today();age=now.year-born.year-((now.month,now.day)<(born.month,born.day))
    except (ValueError,TypeError):return None
    if age<18 or age>120:return None
    return next((i for i,edge in enumerate((25,35,45,60,121)) if age<edge),None)


def boosts(db,viewer,author_ids):
    group=adult_group(viewer)
    if group is None:return {}
    import models
    authors=db.query(models.User).filter(models.User.id.in_(list(author_ids)[:500])).all()
    return {author.id:1.12 for author in authors if adult_group(author)==group}
