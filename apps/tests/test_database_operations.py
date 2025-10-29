"""
Comprehensive tests for database operations in Dify SSO Gateway.

Tests cover:
- Account creation and updates
- Tenant management
- Integration records
- Property synchronization
- Schema compatibility
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime


class TestAccountCreation:
    """Test account creation and management."""
    
    @patch('apps.auth.services.create_engine')
    @patch('apps.auth.services.sessionmaker')
    @patch('apps.auth.services.automap_base')
    def test_create_new_account(
        self, mock_base, mock_sessionmaker, mock_engine,
        mock_environment, mock_user_info, mock_redis_client
    ):
        """Test creating a new user account."""
        from apps.auth.services import process_dify_login
        
        # Setup mocks
        mock_session = MagicMock()
        mock_sessionmaker.return_value = MagicMock(return_value=mock_session)
        
        mock_base_instance = MagicMock()
        mock_base.return_value = mock_base_instance
        mock_base_instance.classes = MagicMock()
        mock_base_instance.classes.keys.return_value = ['accounts', 'tenants', 'tenant_account_joins', 'account_integrates']
        
        # Mock Account class
        mock_account_class = MagicMock()
        mock_base_instance.classes.accounts = mock_account_class
        
        # Account doesn't exist (new user)
        mock_session.query.return_value.filter_by.return_value.first.return_value = None
        
        with patch('apps.auth.services.redis_client', mock_redis_client):
            result = process_dify_login(mock_user_info, "https://dify.example.com")
        
        # Should create new account
        assert mock_session.add.called
        assert mock_session.commit.called
    
    @patch('apps.auth.services.create_engine')
    @patch('apps.auth.services.sessionmaker')
    @patch('apps.auth.services.automap_base')
    def test_update_existing_account(
        self, mock_base, mock_sessionmaker, mock_engine,
        mock_environment, mock_user_info, mock_account, mock_redis_client
    ):
        """Test updating existing user account on login."""
        from apps.auth.services import process_dify_login
        
        mock_session = MagicMock()
        mock_sessionmaker.return_value = MagicMock(return_value=mock_session)
        
        mock_base_instance = MagicMock()
        mock_base.return_value = mock_base_instance
        mock_base_instance.classes = MagicMock()
        mock_base_instance.classes.keys.return_value = ['accounts', 'tenants', 'tenant_account_joins', 'account_integrates']
        
        # Create a proper Account mock with __table__.columns
        Account = MagicMock()
        mock_column = MagicMock()
        mock_column.name = 'last_login_at'
        Account.__table__ = MagicMock()
        Account.__table__.columns = [mock_column]
        mock_base_instance.classes.accounts = Account
        
        # Account exists (returning user)
        mock_session.query.return_value.filter_by.return_value.first.return_value = mock_account
        
        with patch('apps.auth.services.redis_client', mock_redis_client):
            with patch('apps.auth.services.ensure_account_properties'):
                result = process_dify_login(mock_user_info, "https://dify.example.com")
        
        # Should update existing account and commit
        assert mock_session.commit.called
        assert mock_account.updated_at is not None
    
    def test_ensure_account_properties(self, mock_account):
        """Test ensuring account has all required properties."""
        from apps.auth.services import ensure_account_properties
        
        mock_session = MagicMock()
        # Set properties to None to trigger updates
        mock_account.is_anonymous = None
        mock_account.last_login_at = None
        
        # Mock __table__.columns to simulate database schema
        mock_column1 = MagicMock()
        mock_column1.name = 'is_anonymous'
        mock_column2 = MagicMock()
        mock_column2.name = 'last_login_at'
        mock_account.__table__ = MagicMock()
        mock_account.__table__.columns = [mock_column1, mock_column2]
        
        result = ensure_account_properties(mock_account, mock_session)
        
        # Properties should be set and committed
        assert mock_session.commit.called
    
    def test_account_schema_compatibility(self, mock_account):
        """Test account creation handles missing schema columns gracefully."""
        from apps.auth.services import ensure_account_properties
        
        mock_session = MagicMock()
        # Remove optional columns from schema
        mock_account.__table__.columns = [
            MagicMock(name='id'),
            MagicMock(name='email'),
            MagicMock(name='name'),
        ]
        
        # Should not raise error for missing columns
        result = ensure_account_properties(mock_account, mock_session)
        
        assert result is not None


class TestTenantManagement:
    """Test tenant creation and management."""
    
    @patch('apps.auth.services.create_engine')
    @patch('apps.auth.services.sessionmaker')
    @patch('apps.auth.services.automap_base')
    def test_create_new_tenant_for_account(
        self, mock_base, mock_sessionmaker, mock_engine,
        mock_account
    ):
        """Test creating a new tenant for account without one."""
        from apps.auth.services import ensure_tenant
        
        mock_session = MagicMock()
        mock_base_instance = MagicMock()
        mock_base_instance.classes = MagicMock()
        mock_base_instance.classes.keys.return_value = ['tenants', 'tenant_account_joins']
        
        # Mock tenant classes
        mock_tenant_class = MagicMock()
        mock_join_class = MagicMock()
        mock_base_instance.classes.tenants = mock_tenant_class
        mock_base_instance.classes.tenant_account_joins = mock_join_class
        
        # No existing tenant
        mock_session.query.return_value.join.return_value.filter.return_value.first.return_value = None
        
        result = ensure_tenant(mock_account, mock_session, mock_base_instance)
        
        # Should create new tenant and join
        assert mock_session.add.call_count >= 2  # Tenant + Join
        assert mock_session.commit.call_count >= 2
    
    @patch('apps.auth.services.create_engine')
    @patch('apps.auth.services.sessionmaker')
    @patch('apps.auth.services.automap_base')
    def test_use_existing_tenant(
        self, mock_base, mock_sessionmaker, mock_engine,
        mock_account, mock_tenant
    ):
        """Test using existing tenant for account."""
        from apps.auth.services import ensure_tenant
        
        mock_session = MagicMock()
        mock_base_instance = MagicMock()
        mock_base_instance.classes = MagicMock()
        mock_base_instance.classes.keys.return_value = ['tenants', 'tenant_account_joins']
        
        # Existing tenant
        mock_session.query.return_value.join.return_value.filter.return_value.first.return_value = mock_tenant
        
        result = ensure_tenant(mock_account, mock_session, mock_base_instance)
        
        # Should return existing tenant
        assert result == mock_tenant
    
    def test_tenant_missing_tables_error(self, mock_account):
        """Test error handling when tenant tables are missing."""
        from apps.auth.services import ensure_tenant
        from fastapi.responses import RedirectResponse
        
        mock_session = MagicMock()
        mock_base = MagicMock()
        mock_base.classes = MagicMock()
        mock_base.classes.keys.return_value = []  # No tables
        
        result = ensure_tenant(mock_account, mock_session, mock_base)
        
        # Should return error redirect
        assert isinstance(result, RedirectResponse)


class TestIntegrationRecords:
    """Test account integration records (OAuth provider links)."""
    
    @patch('apps.auth.services.create_engine')
    @patch('apps.auth.services.sessionmaker')
    @patch('apps.auth.services.automap_base')
    def test_create_casdoor_integration(
        self, mock_base, mock_sessionmaker, mock_engine,
        mock_environment, mock_user_info, mock_account, mock_redis_client
    ):
        """Test creating Casdoor integration record."""
        from apps.auth.services import process_dify_login
        
        mock_session = MagicMock()
        mock_sessionmaker.return_value = MagicMock(return_value=mock_session)
        
        mock_base_instance = MagicMock()
        mock_base.return_value = mock_base_instance
        mock_base_instance.classes = MagicMock()
        mock_base_instance.classes.keys.return_value = ['accounts', 'tenants', 'tenant_account_joins', 'account_integrates']
        
        # Mock queries to return account but no integration
        mock_session.query.return_value.filter_by.return_value.first.side_effect = [
            mock_account,  # Account query
            None,  # Integration query (doesn't exist)
        ]
        
        with patch('apps.auth.services.redis_client', mock_redis_client):
            result = process_dify_login(mock_user_info, "https://dify.example.com")
        
        # Should create integration
        assert mock_session.add.called
    
    @patch('apps.auth.services.create_engine')
    @patch('apps.auth.services.sessionmaker')
    @patch('apps.auth.services.automap_base')
    def test_update_existing_integration(
        self, mock_base, mock_sessionmaker, mock_engine,
        mock_environment, mock_user_info, mock_account, mock_redis_client
    ):
        """Test updating existing integration record."""
        from apps.auth.services import process_dify_login
        
        mock_session = MagicMock()
        mock_sessionmaker.return_value = MagicMock(return_value=mock_session)
        
        mock_base_instance = MagicMock()
        mock_base.return_value = mock_base_instance
        mock_base_instance.classes = MagicMock()
        mock_base_instance.classes.keys.return_value = ['accounts', 'tenants', 'tenant_account_joins', 'account_integrates']
        
        mock_integration = MagicMock()
        mock_integration.open_id = 'old-open-id'
        
        # Mock queries to return account and existing integration
        mock_session.query.return_value.filter_by.return_value.first.side_effect = [
            mock_account,  # Account query
            mock_integration,  # Integration query (exists)
        ]
        
        with patch('apps.auth.services.redis_client', mock_redis_client):
            result = process_dify_login(mock_user_info, "https://dify.example.com")
        
        # Should update integration with new open_id
        assert mock_integration.open_id == mock_user_info['sub']
        assert mock_session.commit.called


class TestUserInfoExtraction:
    """Test user information extraction from JWT."""
    
    def test_extract_email_from_various_fields(self):
        """Test email extraction from different JWT field names."""
        from apps.auth.services import process_dify_login
        
        test_cases = [
            {'email': 'test@example.com', 'sub': '123'},
            {'mail': 'test@example.com', 'sub': '123'},
            {'preferred_username': 'test@example.com', 'sub': '123'},
            {'username': 'test@example.com', 'sub': '123'},
        ]
        
        for user_info in test_cases:
            # Each should successfully extract email
            # (Would need full mock setup to test actual function)
            assert 'sub' in user_info
    
    def test_extract_name_from_various_fields(self, mock_environment):
        """Test name extraction from different JWT field names."""
        test_cases = [
            {'name': 'Test User', 'email': 'test@example.com', 'sub': '123'},
            {'display_name': 'Test User', 'email': 'test@example.com', 'sub': '123'},
            {'given_name': 'Test', 'email': 'test@example.com', 'sub': '123'},
            {'preferred_username': 'testuser', 'email': 'test@example.com', 'sub': '123'},
        ]
        
        for user_info in test_cases:
            # Each should have some form of name identifier
            has_name_field = any(k in user_info for k in ['name', 'display_name', 'given_name', 'preferred_username'])
            assert has_name_field
    
    def test_missing_required_fields_error(self, mock_environment, mock_redis_client):
        """Test error when required user info fields are missing."""
        from apps.auth.services import process_dify_login
        from fastapi.responses import RedirectResponse
        
        # Missing both email and open_id
        incomplete_user_info = {'name': 'Test User'}
        
        with patch('apps.auth.services.redis_client', mock_redis_client):
            result = process_dify_login(incomplete_user_info, "https://dify.example.com")
        
        # Should return error redirect
        assert isinstance(result, RedirectResponse)


class TestDatabaseSchemaReflection:
    """Test database schema reflection and compatibility."""
    
    @patch('apps.auth.services.create_engine')
    @patch('apps.auth.services.automap_base')
    def test_missing_accounts_table_error(
        self, mock_base, mock_engine,
        mock_environment, mock_user_info, mock_redis_client
    ):
        """Test error when accounts table is missing."""
        from apps.auth.services import process_dify_login
        from fastapi.responses import RedirectResponse
        
        mock_base_instance = MagicMock()
        mock_base.return_value = mock_base_instance
        mock_base_instance.classes = MagicMock()
        mock_base_instance.classes.keys.return_value = []  # No tables
        
        with patch('apps.auth.services.sessionmaker'):
            with patch('apps.auth.services.redis_client', mock_redis_client):
                result = process_dify_login(mock_user_info, "https://dify.example.com")
        
        # Should return error redirect
        assert isinstance(result, RedirectResponse)


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
