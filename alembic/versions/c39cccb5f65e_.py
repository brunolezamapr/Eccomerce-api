"""empty message

Revision ID: c39cccb5f65e
Revises: 3e667590ea3d
Create Date: 2026-12-23 16:01:20.252138

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c39cccb5f65e'
down_revision: Union[str, Sequence[str], None] = '3e667590ea3d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
