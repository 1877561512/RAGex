from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import (
    get_current_admin,
    get_current_user,
    get_password_hash,
    verify_password,
    create_access_token,
)
from app.database import get_sys_db, KnowledgeSessionLocal
from app.models import User, OperationLog, Document, ModelConfig
from app.schemas import UserLogin, Token, UserOut, UserCreate, UserUpdate, ProfileUpdate

router = APIRouter(prefix="/api", tags=["认证与用户"])


def ensure_username_available(db: Session, username: str, exclude_id: int | None = None):
    """用户名全局唯一（忽略大小写与首尾空格）。"""
    name = username.strip()
    if not name:
        raise HTTPException(status_code=400, detail="用户名不能为空")
    query = db.query(User).filter(func.lower(User.username) == name.lower())
    if exclude_id is not None:
        query = query.filter(User.id != exclude_id)
    if query.first():
        raise HTTPException(status_code=400, detail="用户名已存在，请换一个")
    return name


@router.post("/auth/login", response_model=Token)
def login(payload: UserLogin, db: Session = Depends(get_sys_db)):
    user = db.query(User).filter(User.username == payload.username).first()
    if not user or user.disabled or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    return Token(access_token=create_access_token(user.username))


@router.post("/auth/register", response_model=Token)
def register(payload: UserCreate, db: Session = Depends(get_sys_db)):
    """自助注册，注册用户一律为普通角色。"""
    if not payload.password:
        raise HTTPException(status_code=400, detail="密码不能为空")
    username = ensure_username_available(db, payload.username)
    user = User(
        username=username,
        password_hash=get_password_hash(payload.password),
        role="user",
    )
    db.add(user)
    db.add(OperationLog(user_id=None, user_name=username, action="register", target=username))
    db.commit()
    return Token(access_token=create_access_token(user.username))


@router.get("/auth/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


@router.put("/auth/me", response_model=UserOut)
def update_me(payload: ProfileUpdate, db: Session = Depends(get_sys_db), current_user: User = Depends(get_current_user)):
    """个人设置：修改自己的用户名和密码（改密码需验证旧密码）。"""
    if payload.username and payload.username.strip():
        current_user.username = ensure_username_available(
            db, payload.username, exclude_id=current_user.id
        )

    if payload.new_password:
        if not payload.old_password or not verify_password(payload.old_password, current_user.password_hash):
            raise HTTPException(status_code=400, detail="旧密码不正确")
        if len(payload.new_password) < 4:
            raise HTTPException(status_code=400, detail="新密码至少 4 位")
        current_user.password_hash = get_password_hash(payload.new_password)

    db.add(
        OperationLog(
            user_id=current_user.id,
            user_name=current_user.username,
            action="update_profile",
            target=current_user.username,
        )
    )
    db.commit()
    db.refresh(current_user)
    return current_user


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_sys_db), admin: User = Depends(get_current_admin)):
    return db.query(User).all()


@router.post("/users", response_model=UserOut)
def create_user(payload: UserCreate, db: Session = Depends(get_sys_db), admin: User = Depends(get_current_admin)):
    username = ensure_username_available(db, payload.username)
    user = User(
        username=username,
        password_hash=get_password_hash(payload.password),
        role=payload.role if payload.role in ("user", "admin") else "user",
    )
    db.add(user)
    db.add(OperationLog(user_id=admin.id, user_name=admin.username, action="create_user", target=username))
    db.commit()
    db.refresh(user)
    return user


@router.put("/users/{user_id}/toggle")
def toggle_user(user_id: int, db: Session = Depends(get_sys_db), admin: User = Depends(get_current_admin)):
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="不能禁用当前登录的管理员账号")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    # 禁止禁用最后一个启用的管理员，避免系统无人可管理
    if user.role == "admin" and user.disabled is False:
        active_admins = db.query(func.count(User.id)).filter(
            User.role == "admin", User.disabled.is_(False)
        ).scalar()
        if active_admins <= 1:
            raise HTTPException(status_code=400, detail="不能禁用最后一个启用的管理员")
    user.disabled = not user.disabled
    db.add(OperationLog(user_id=admin.id, user_name=admin.username, action="toggle_user", target=user.username))
    db.commit()
    return {"disabled": user.disabled}


@router.put("/users/{user_id}/password")
def reset_password(user_id: int, password: str, db: Session = Depends(get_sys_db), admin: User = Depends(get_current_admin)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    user.password_hash = get_password_hash(password)
    db.add(OperationLog(user_id=admin.id, user_name=admin.username, action="reset_password", target=user.username))
    db.commit()
    return {"ok": True}


@router.put("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, payload: UserUpdate, db: Session = Depends(get_sys_db), admin: User = Depends(get_current_admin)):
    """管理员修改用户：用户名、密码、角色（可以修改自己）。"""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    name = ensure_username_available(db, payload.username, exclude_id=user_id)
    user.username = name
    if payload.password:
        user.password_hash = get_password_hash(payload.password)
    if payload.role in ("user", "admin"):
        user.role = payload.role
    db.add(OperationLog(user_id=admin.id, user_name=admin.username, action="update_user", target=name))
    db.commit()
    db.refresh(user)
    return user


@router.delete("/users/{user_id}")
def delete_user(user_id: int, db: Session = Depends(get_sys_db), admin: User = Depends(get_current_admin)):
    """管理员删除其他用户；不能删除自己。"""
    if user_id == admin.id:
        raise HTTPException(status_code=400, detail="不能删除当前登录的管理员账号")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="用户不存在")
    if user.role == "admin":
        active_admins = db.query(func.count(User.id)).filter(
            User.role == "admin", User.disabled.is_(False)
        ).scalar()
        if active_admins <= 1:
            raise HTTPException(status_code=400, detail="不能删除最后一个启用的管理员")
    name = user.username
    # 清理关联数据，避免留下孤儿记录；历史日志先保留用户名快照
    db.query(ModelConfig).filter(ModelConfig.owner_id == user_id).delete()
    db.query(OperationLog).filter(
        OperationLog.user_id == user_id,
        OperationLog.user_name.is_(None),
    ).update({OperationLog.user_name: name})
    db.query(OperationLog).filter(OperationLog.user_id == user_id).update({OperationLog.user_id: None})
    # documents 在知识库，跨库更新上传者为 NULL
    kb = KnowledgeSessionLocal()
    try:
        kb.query(Document).filter(Document.uploader_id == user_id).update({Document.uploader_id: None})
        kb.commit()
    finally:
        kb.close()
    db.delete(user)
    db.add(OperationLog(user_id=admin.id, user_name=admin.username, action="delete_user", target=name))
    db.commit()
    return {"ok": True}
