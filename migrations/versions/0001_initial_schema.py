"""Initial schema creation

Revision ID: 0001
Revises: 
Create Date: 2024-08-13 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create events table
    op.create_table('events',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('title', sa.String(length=500), nullable=False),
        sa.Column('venue', sa.String(length=300), nullable=False),
        sa.Column('address', sa.String(length=500), nullable=True),
        sa.Column('start_datetime', sa.DateTime(timezone=True), nullable=False),
        sa.Column('end_datetime', sa.DateTime(timezone=True), nullable=True),
        sa.Column('price', sa.String(length=100), nullable=True),
        sa.Column('is_free', sa.Boolean(), nullable=True),
        sa.Column('organizer_contact', sa.String(length=500), nullable=True),
        sa.Column('event_url', sa.String(length=1000), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('age_restriction', sa.String(length=100), nullable=True),
        sa.Column('event_types', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.Column('original_image_path', sa.String(length=1000), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Create indexes for events
    op.create_index(op.f('ix_events_title'), 'events', ['title'], unique=False)
    op.create_index(op.f('ix_events_start_datetime'), 'events', ['start_datetime'], unique=False)
    op.create_index(op.f('ix_events_is_free'), 'events', ['is_free'], unique=False)

    # Create completed_sessions table
    op.create_table('completed_sessions',
        sa.Column('id', sa.String(length=36), nullable=False),
        sa.Column('admin_id', sa.Integer(), nullable=False),
        sa.Column('chat_id', sa.Integer(), nullable=False),
        sa.Column('final_state', sa.String(length=50), nullable=False),
        sa.Column('event_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('total_duration_seconds', sa.Float(), nullable=True),
        sa.Column('message_count', sa.Integer(), nullable=True),
        sa.Column('llm_extractions_count', sa.Integer(), nullable=True),
        sa.Column('field_corrections_count', sa.Integer(), nullable=True),
        sa.Column('retry_count', sa.Integer(), nullable=True),
        sa.Column('message_history', sa.JSON(), nullable=True),
        sa.Column('llm_extractions', sa.JSON(), nullable=True),
        sa.Column('field_corrections', sa.JSON(), nullable=True),
        sa.Column('final_event_data', sa.JSON(), nullable=True),
        sa.Column('corrected_fields', sa.JSON(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Create indexes for completed_sessions
    op.create_index(op.f('ix_completed_sessions_admin_id'), 'completed_sessions', ['admin_id'], unique=False)
    op.create_index(op.f('ix_completed_sessions_final_state'), 'completed_sessions', ['final_state'], unique=False)
    op.create_index(op.f('ix_completed_sessions_event_id'), 'completed_sessions', ['event_id'], unique=False)

    # Create admin_actions table
    op.create_table('admin_actions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('admin_id', sa.Integer(), nullable=False),
        sa.Column('action_type', sa.String(length=100), nullable=False),
        sa.Column('session_id', sa.String(length=36), nullable=True),
        sa.Column('action_details', sa.JSON(), nullable=True),
        sa.Column('timestamp', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Create indexes for admin_actions
    op.create_index(op.f('ix_admin_actions_admin_id'), 'admin_actions', ['admin_id'], unique=False)
    op.create_index(op.f('ix_admin_actions_action_type'), 'admin_actions', ['action_type'], unique=False)
    op.create_index(op.f('ix_admin_actions_session_id'), 'admin_actions', ['session_id'], unique=False)

    # Create llm_calls table
    op.create_table('llm_calls',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('session_id', sa.String(length=36), nullable=True),
        sa.Column('model_name', sa.String(length=100), nullable=False),
        sa.Column('prompt_version', sa.String(length=50), nullable=True),
        sa.Column('success', sa.Boolean(), nullable=False),
        sa.Column('processing_time_seconds', sa.Float(), nullable=True),
        sa.Column('tokens_used', sa.Integer(), nullable=True),
        sa.Column('confidence_score', sa.Float(), nullable=True),
        sa.Column('input_data', sa.JSON(), nullable=True),
        sa.Column('output_data', sa.JSON(), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('timestamp', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Create indexes for llm_calls
    op.create_index(op.f('ix_llm_calls_session_id'), 'llm_calls', ['session_id'], unique=False)
    op.create_index(op.f('ix_llm_calls_model_name'), 'llm_calls', ['model_name'], unique=False)
    op.create_index(op.f('ix_llm_calls_success'), 'llm_calls', ['success'], unique=False)


def downgrade() -> None:
    # Drop all tables in reverse order
    op.drop_table('llm_calls')
    op.drop_table('admin_actions')
    op.drop_table('completed_sessions')
    op.drop_table('events')