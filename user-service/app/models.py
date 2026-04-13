from pydantic import BaseModel

class User(BaseModel):
    id: int
    name: str
    email: str
    role: str

MOCK_USERS = {
    1: User(id=1, name="Alice Inwonderland", email="alice@example.com", role="admin"),
    2: User(id=2, name="Bob Builder", email="bob@example.com", role="user"),
    3: User(id=3, name="Charlie Chaplin", email="charlie@example.com", role="user"),
}
