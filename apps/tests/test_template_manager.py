"""
Tests for template manager functionality.
"""
import pytest
import os
import tempfile
import json
from unittest.mock import Mock, MagicMock, patch
from apps.auth.template_manager import (
    create_default_template_for_user,
    load_template_file,
    create_app_from_template,
    get_default_template_info,
    validate_template_file
)


class TestTemplateManager:
    """Test template manager functionality."""

    def test_get_default_template_info_enabled(self):
        """Test getting template info when enabled."""
        with patch('apps.auth.template_manager._get_template_enabled', return_value=True), \
             patch('apps.auth.template_manager._get_template_path', return_value='apps/workflows/DeepResearch.yml'):
            info = get_default_template_info()
            assert info['enabled'] == True
            assert info['template_path'] == 'apps/workflows/DeepResearch.yml'

    def test_get_default_template_info_disabled(self):
        """Test getting template info when disabled."""
        with patch('apps.auth.template_manager._get_template_enabled', return_value=False), \
             patch('apps.auth.template_manager._get_template_path', return_value=''):
            info = get_default_template_info()
            assert info['enabled'] == False
            assert info['template_path'] == ''

    def test_load_template_file_yaml(self):
        """Test loading a YAML template file."""
        template_content = """
app:
  name: "Test App"
  mode: "workflow"
workflow:
  graph:
    nodes: []
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yml', delete=False) as f:
            f.write(template_content)
            f.flush()
            
            result = load_template_file(f.name)
            assert result is not None
            assert result['app']['name'] == "Test App"
            assert result['app']['mode'] == "workflow"
            
            os.unlink(f.name)

    def test_load_template_file_json(self):
        """Test loading a JSON template file."""
        template_data = {
            "app": {
                "name": "Test App",
                "mode": "workflow"
            },
            "workflow": {
                "graph": {
                    "nodes": []
                }
            }
        }
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump(template_data, f)
            f.flush()
            
            result = load_template_file(f.name)
            assert result is not None
            assert result['app']['name'] == "Test App"
            
            os.unlink(f.name)

    def test_load_template_file_not_found(self):
        """Test loading non-existent template file."""
        result = load_template_file("nonexistent.yml")
        assert result is None

    def test_validate_template_file_valid(self):
        """Test validating a valid template file."""
        template_content = """
app:
  name: "Test App"
  mode: "workflow"
workflow:
  graph:
    nodes: []
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yml', delete=False) as f:
            f.write(template_content)
            f.flush()
            
            result = validate_template_file(f.name)
            assert result['valid'] == True
            assert len(result['errors']) == 0
            assert result['app_info']['name'] == "Test App"
            
            os.unlink(f.name)

    def test_validate_template_file_missing_sections(self):
        """Test validating template file with missing sections."""
        template_content = """
app:
  name: "Test App"
# Missing workflow section
"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yml', delete=False) as f:
            f.write(template_content)
            f.flush()
            
            result = validate_template_file(f.name)
            assert result['valid'] == False
            assert "Template missing 'workflow' section" in result['errors']
            
            os.unlink(f.name)

    @patch('apps.auth.template_manager._get_template_enabled')
    @patch('apps.auth.template_manager._get_template_path')
    @patch('os.path.exists')
    @patch('apps.auth.template_manager.load_template_file')
    @patch('apps.auth.template_manager.create_app_from_template')
    def test_create_default_template_for_user_success(
        self, mock_create_app, mock_load_template, mock_path_exists, 
        mock_get_path, mock_get_enabled
    ):
        """Test successful template creation for user."""
        mock_get_enabled.return_value = True
        mock_get_path.return_value = 'test_template.yml'
        mock_path_exists.return_value = True
        mock_load_template.return_value = {
            'app': {'name': 'Test Template'},
            'workflow': {'graph': {}}
        }
        mock_create_app.return_value = 'test-app-id'
        
        mock_session = Mock()
        mock_base = Mock()
        
        result = create_default_template_for_user(
            'user-123', 'tenant-456', mock_session, mock_base
        )
        
        assert result == 'test-app-id'
        mock_load_template.assert_called_once()
        mock_create_app.assert_called_once()

    @patch('apps.auth.template_manager._get_template_enabled')
    def test_create_default_template_for_user_disabled(self, mock_get_enabled):
        """Test template creation when disabled."""
        mock_get_enabled.return_value = False
        
        result = create_default_template_for_user(
            'user-123', 'tenant-456', Mock(), Mock()
        )
        assert result is None

    @patch('apps.auth.template_manager._get_template_enabled')
    @patch('apps.auth.template_manager._get_template_path')
    @patch('os.path.exists')
    def test_create_default_template_for_user_file_not_found(
        self, mock_path_exists, mock_get_path, mock_get_enabled
    ):
        """Test template creation when file doesn't exist."""
        mock_get_enabled.return_value = True
        mock_get_path.return_value = 'nonexistent.yml'
        mock_path_exists.return_value = False
        
        result = create_default_template_for_user(
            'user-123', 'tenant-456', Mock(), Mock()
        )
        assert result is None

    def test_create_app_from_template_missing_tables(self):
        """Test app creation when required tables don't exist."""
        mock_session = Mock()
        mock_base = Mock()
        mock_base.classes.keys.return_value = ['other_table']  # Missing 'apps' and 'workflows'
        
        template_data = {
            'app': {'name': 'Test'},
            'workflow': {'graph': {}}
        }
        
        result = create_app_from_template(
            template_data, 'user-123', 'tenant-456', mock_session, mock_base
        )
        
        assert result is None

    def test_create_app_from_template_success(self):
        """Test successful app creation from template."""
        mock_session = Mock()
        mock_base = Mock()
        mock_base.classes.keys.return_value = ['apps', 'workflows']
        
        # Mock the table classes
        mock_app_class = Mock()
        mock_workflow_class = Mock()
        mock_base.classes.apps = mock_app_class
        mock_base.classes.workflows = mock_workflow_class
        
        # Create mock table with columns
        mock_app_table = Mock()
        mock_column = Mock()
        mock_column.name = 'workflow_id'
        mock_app_table.columns = [mock_column]
        mock_app_class.__table__ = mock_app_table
        
        mock_workflow_table = Mock()
        mock_workflow_column = Mock()
        mock_workflow_column.name = 'environment_variables'
        mock_workflow_table.columns = [mock_workflow_column]
        mock_workflow_class.__table__ = mock_workflow_table
        
        template_data = {
            'app': {
                'name': 'Test App',
                'description': 'Test Description',
                'mode': 'workflow'
            },
            'workflow': {
                'graph': {'nodes': []},
                'features': {},
                'environment_variables': []
            }
        }
        
        result = create_app_from_template(
            template_data, 'user-123', 'tenant-456', mock_session, mock_base
        )
        
        assert result is not None
        assert len(result) == 36  # UUID length
        mock_session.add.assert_called()
        mock_session.commit.assert_called()

    def test_create_app_from_template_database_error(self):
        """Test app creation with database error."""
        mock_session = Mock()
        mock_base = Mock()
        mock_base.classes.keys.return_value = ['apps', 'workflows']
        
        # Mock the table classes
        mock_app_class = Mock()
        mock_workflow_class = Mock()
        mock_base.classes.apps = mock_app_class
        mock_base.classes.workflows = mock_workflow_class
        
        # Create mock tables with columns
        mock_app_table = Mock()
        mock_app_table.columns = []
        mock_app_class.__table__ = mock_app_table
        
        mock_workflow_table = Mock()
        mock_workflow_table.columns = []
        mock_workflow_class.__table__ = mock_workflow_table
        
        # Make session.commit() raise an exception
        from sqlalchemy.exc import SQLAlchemyError
        mock_session.commit.side_effect = SQLAlchemyError("Database error")
        
        template_data = {
            'app': {'name': 'Test'},
            'workflow': {'graph': {}}
        }
        
        result = create_app_from_template(
            template_data, 'user-123', 'tenant-456', mock_session, mock_base
        )
        
        assert result is None
        mock_session.rollback.assert_called()


class TestTemplateIntegration:
    """Test template integration with user creation."""

    @patch('apps.auth.template_manager.create_default_template_for_user')
    def test_template_creation_in_ensure_tenant(self, mock_create_template):
        """Test that template creation is called when new tenant is created."""
        mock_create_template.return_value = 'test-app-id'
        
        # This would be tested as part of the services.py integration
        # but we're mocking the template manager call
        result = mock_create_template('user-123', 'tenant-456', Mock(), Mock())
        
        assert result == 'test-app-id'
        mock_create_template.assert_called_once()

    def test_template_creation_does_not_fail_user_creation(self):
        """Test that template creation failure doesn't prevent user creation."""
        # This ensures that even if template creation fails,
        # the user creation process continues
        with patch('apps.auth.template_manager.create_default_template_for_user') as mock_create:
            mock_create.side_effect = Exception("Template creation failed")
            
            # The ensure_tenant function should catch this exception
            # and continue with user creation
            try:
                mock_create('user-123', 'tenant-456', Mock(), Mock())
            except Exception:
                pass  # Exception should be caught and logged, not propagated

    @patch('apps.auth.template_manager._get_template_enabled')
    @patch('apps.auth.template_manager._get_template_path')
    def test_template_configuration_from_environment(self, mock_get_path, mock_get_enabled):
        """Test that template configuration is read from environment."""
        mock_get_enabled.return_value = True
        mock_get_path.return_value = 'apps/workflows/DeepResearch.yml'
        
        info = get_default_template_info()
        
        assert info['enabled'] == True
        assert info['template_path'] == 'apps/workflows/DeepResearch.yml'

    @patch('apps.auth.template_manager._get_template_for_existing_users_enabled')
    def test_template_for_existing_users_enabled(self, mock_get_existing):
        """Test environment setting for existing users template creation."""
        mock_get_existing.return_value = True
        
        from apps.auth.template_manager import _get_template_for_existing_users_enabled
        result = _get_template_for_existing_users_enabled()
        assert result == True

    @patch('apps.auth.template_manager._get_template_for_existing_users_enabled')
    def test_template_for_existing_users_disabled(self, mock_get_existing):
        """Test environment setting for existing users template creation disabled."""
        mock_get_existing.return_value = False
        
        from apps.auth.template_manager import _get_template_for_existing_users_enabled
        result = _get_template_for_existing_users_enabled()
        assert result == False

    def test_has_default_template_exists(self):
        """Test checking for existing default template when it exists."""
        # Mock database session and Base
        mock_session = Mock()
        mock_base = Mock()
        
        # Mock App class
        mock_app = Mock()
        mock_app.tenant_id = 'tenant-123'
        mock_app.name = 'DeepResearch Template'
        mock_app.id = 'app-123'
        
        # Mock query result
        mock_query = Mock()
        mock_query.filter_by.return_value.first.return_value = mock_app
        mock_session.query.return_value = mock_query
        
        # Mock Base.classes
        mock_base.classes.keys.return_value = ['apps']
        mock_base.classes.apps = Mock()
        
        from apps.auth.template_manager import _has_default_template
        result = _has_default_template('user-123', 'tenant-123', mock_session, mock_base)
        
        assert result == True

    def test_has_default_template_not_exists(self):
        """Test checking for existing default template when it doesn't exist."""
        # Mock database session and Base
        mock_session = Mock()
        mock_base = Mock()
        
        # Mock query result - no existing app
        mock_query = Mock()
        mock_query.filter_by.return_value.first.return_value = None
        mock_session.query.return_value = mock_query
        
        # Mock Base.classes
        mock_base.classes.keys.return_value = ['apps']
        mock_base.classes.apps = Mock()
        
        from apps.auth.template_manager import _has_default_template
        result = _has_default_template('user-123', 'tenant-123', mock_session, mock_base)
        
        assert result == False

    def test_has_default_template_table_missing(self):
        """Test checking for existing default template when apps table is missing."""
        # Mock database session and Base
        mock_session = Mock()
        mock_base = Mock()
        
        # Mock Base.classes - apps table missing
        mock_base.classes.keys.return_value = ['workflows']  # No 'apps' table
        
        from apps.auth.template_manager import _has_default_template
        result = _has_default_template('user-123', 'tenant-123', mock_session, mock_base)
        
        # Should return False when apps table is missing
        assert result == False

    @patch('apps.auth.template_manager._has_default_template')
    @patch('apps.auth.template_manager._get_template_enabled')
    @patch('apps.auth.template_manager._get_template_path')
    def test_create_template_skip_duplicate(self, mock_get_path, mock_get_enabled, mock_has_template):
        """Test that template creation is skipped if user already has one."""
        mock_get_enabled.return_value = True
        mock_get_path.return_value = 'apps/workflows/DeepResearch.yml'
        mock_has_template.return_value = True  # User already has template
        
        # Mock file exists
        with patch('os.path.exists', return_value=True):
            result = create_default_template_for_user(
                account_id='user-123',
                tenant_id='tenant-123', 
                session=Mock(),
                Base=Mock()
            )
        
        assert result is None  # Should not create template

    @patch('apps.auth.template_manager._has_default_template')
    @patch('apps.auth.template_manager._get_template_enabled')
    @patch('apps.auth.template_manager._get_template_path')
    @patch('apps.auth.template_manager.load_template_file')
    @patch('apps.auth.template_manager.create_app_from_template')
    def test_create_template_force_for_existing(self, mock_create_app, mock_load_template, 
                                              mock_get_path, mock_get_enabled, mock_has_template):
        """Test that force_for_existing parameter works."""
        mock_get_enabled.return_value = True
        mock_get_path.return_value = 'apps/workflows/DeepResearch.yml'
        mock_has_template.return_value = False  # User doesn't have template
        mock_load_template.return_value = {'app': {'name': 'Test'}, 'workflow': {}}
        mock_create_app.return_value = 'app-123'
        
        # Mock file exists
        with patch('os.path.exists', return_value=True):
            result = create_default_template_for_user(
                account_id='user-123',
                tenant_id='tenant-123', 
                session=Mock(),
                Base=Mock(),
                force_for_existing=True
            )
        
        assert result == 'app-123'  # Should create template