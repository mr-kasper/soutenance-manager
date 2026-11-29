from pydantic import BaseModel


class RoomBase(BaseModel):
    name: str
    location: str | None = None
    capacity: int | None = None
    is_active: bool = True


class RoomCreate(RoomBase):
    pass


class RoomUpdate(BaseModel):
    name: str | None = None
    location: str | None = None
    capacity: int | None = None
    is_active: bool | None = None


class Room(RoomBase):
    id: int

    class Config:
        from_attributes = True
