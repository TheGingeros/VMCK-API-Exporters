import sys
import json
import os
import tempfile
import urllib.request
import urllib.parse
import urllib.error
import uuid
import mimetypes

# classic import of krita widgets
from krita import Extension, Krita, InfoObject
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QLineEdit, 
    QComboBox, QPushButton, QMessageBox, QGroupBox, 
    QTabWidget, QWidget, QListWidget, QListWidgetItem, 
    QApplication, QHBoxLayout
)
from PyQt5.QtCore import Qt


EXTENSION_ID = 'pykrita_vmck_exporter'
MENU_ENTRY = 'VMCK Exporter' 
API_BASE_URL = "http://vmck.sic.cz:3000"
TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiIxMDYwZmY1NC00ZWI1LTQ1MGYtYjQwZi0wZmJkYThkYzJlMTYiLCJpYXQiOjE2Mzg5NTY3ODN9.9yL8H5ELPVLzP8J7hNVsk_JzIvbdDYxsua3DaQ54L3E"

# Helper Class for Multipart/Form-Data (Urllib implementation) - some AI help was used here to avoid requests import
# It could have been avoided my using the krita pip extension and importing requests but where is the fun in that :) We are at FIT CTU
class MultipartForm:
    """
    A helper class to build 'multipart/form-data' bodies manually.
    Standard Python 'urllib' does not handle multipart encoding out of the box,
    so we must buld the byte headers and boundaries ourselves.
    """
    def __init__(self):
        # Generate a random boundary string to separate parts
        self.boundary = uuid.uuid4().hex
        self.content_type = f'multipart/form-data; boundary={self.boundary}'
        self.buffer = []

    def add_field(self, name, value):
        """Add a simple text field to the form."""
        self.buffer.append(f'--{self.boundary}')
        self.buffer.append(f'Content-Disposition: form-data; name="{name}"')
        self.buffer.append('')
        self.buffer.append(str(value))

    def get_body(self, file_info_list):
        """Construct the final byte array body"""
        body = b''
        # Add text fields from buffer
        for line in self.buffer:
            body += line.encode('utf-8') + b'\r\n'
        
        # Add binary files
        for name, filename, content, mime in file_info_list:
            body += f'--{self.boundary}\r\n'.encode('utf-8')
            body += f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'.encode('utf-8')
            body += f'Content-Type: {mime}\r\n\r\n'.encode('utf-8')
            body += content + b'\r\n'
            
        # Add closing boundary
        body += f'--{self.boundary}--\r\n'.encode('utf-8')
        return body

# Main UI Dialog
class VmckDialog(QDialog):
    """
    The main GUI window for the plugin. Inherits from QDialog to appear as a window within Krita.
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("VMCK Exporter")
        self.resize(420, 580)
        self.app = Krita.instance()
        
        # Retrieve the last used Object ID from Krita's persistent settings
        # this might not be the best use, but it felt good to have the id saved when restarting krita
        last_id = self.app.readSetting("VMCK_Plugin", "target_id", "")

        main_layout = QVBoxLayout()
        main_layout.setSpacing(15)
        self.setLayout(main_layout)

        # Connection Settings (Group Box)
        # GroupBox creates a visual frame around the connection inputs
        self.conn_group = QGroupBox("Connection Settings")
        conn_layout = QVBoxLayout()
        
        lbl_id = QLabel("3D Object ID from API:")
        lbl_id.setStyleSheet("color: #888; font-size: 10px; text-transform: uppercase;")
        conn_layout.addWidget(lbl_id)

        self.obj_id_input = QLineEdit(last_id)
        self.obj_id_input.setPlaceholderText("e.g., 507f191e810c...")
        self.obj_id_input.setStyleSheet("padding: 5px;")
        conn_layout.addWidget(self.obj_id_input)

        # Status label to give user feedback without popups
        self.lbl_status = QLabel("Ready to connect")
        self.lbl_status.setAlignment(Qt.AlignRight)
        self.lbl_status.setStyleSheet("color: #666; font-style: italic;")
        conn_layout.addWidget(self.lbl_status)

        self.conn_group.setLayout(conn_layout)
        main_layout.addWidget(self.conn_group)

        # Tabs upload and download
        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs)

        # UPLOAD
        self.upload_tab = QWidget()
        self.upload_layout = QVBoxLayout()
        self.upload_layout.setSpacing(10)
        self.upload_tab.setLayout(self.upload_layout)
        
        # UI for selecting Texture Type (basecolor, normal, etc.)
        lbl_type = QLabel("Texture Map Type:")
        lbl_type.setStyleSheet("font-weight: bold;")
        self.upload_layout.addWidget(lbl_type)

        self.texture_type_combo = QComboBox()
        self.texture_type_combo.addItems([
            "basecolor", "specular", "metallic", 
            "roughness", "normal", "height", "ao"
        ])
        self.texture_type_combo.setStyleSheet("padding: 5px;")
        self.upload_layout.addWidget(self.texture_type_combo)
        
        # UI for optional Filename
        self.upload_layout.addSpacing(5)
        lbl_name = QLabel("Asset Filename (Optional):")
        lbl_name.setStyleSheet("font-weight: bold;")
        self.upload_layout.addWidget(lbl_name)

        self.filename_input = QLineEdit()
        self.filename_input.setPlaceholderText("auto-generated if empty")
        self.filename_input.setStyleSheet("padding: 5px;")
        self.upload_layout.addWidget(self.filename_input)

        self.upload_layout.addStretch()

        # Upload Button
        self.btn_upload = QPushButton("Export to Server")
        self.btn_upload.clicked.connect(self.upload_texture)
        self.btn_upload.setStyleSheet("""
            QPushButton {
                padding: 10px;
                font-weight: bold;
            }
        """)
        self.upload_layout.addWidget(self.btn_upload)



        # DOWNLOAD
        self.download_tab = QWidget()
        self.download_layout = QVBoxLayout()
        self.download_tab.setLayout(self.download_layout)

        # Horizontal layout for the top bar (Refresh button)
        top_bar = QHBoxLayout()
        self.btn_refresh = QPushButton("Refresh Texture List")
        self.btn_refresh.clicked.connect(self.load_texture_list)
        self.btn_refresh.setStyleSheet("padding: 6px;")
        top_bar.addWidget(self.btn_refresh)
        self.download_layout.addLayout(top_bar)

        # List Widget to display textures fetched from API
        self.list_widget = QListWidget()
        self.list_widget.setAlternatingRowColors(True)
        self.download_layout.addWidget(self.list_widget)

        # Download Button
        self.btn_download = QPushButton("Import Selected")
        self.btn_download.clicked.connect(self.download_texture)
        self.btn_download.setStyleSheet("""
            QPushButton {
                padding: 10px;
                font-weight: bold;
            }
        """)
        self.download_layout.addWidget(self.btn_download)

        # Add sub-widgets to the tab container
        self.tabs.addTab(self.upload_tab, "Export Texture/s")
        self.tabs.addTab(self.download_tab, "Import Texture/s")

    def save_settings_id(self):
        """Save the current Object ID to Krita's settings."""
        self.app.writeSetting("VMCK_Plugin", "target_id", self.obj_id_input.text())

    def _save_canvas_to_temp(self):
        """
        Exports the currently active Krita document to a temporary PNG file.
        Returns the file path on true, or None on false.
        """
        doc = self.app.activeDocument()
        if not doc: return None
        
        # Infoobject is used to configure export parameters
        info = InfoObject()
        info.setProperty("alpha", True)
        info.setProperty("compression", 9)
        info.setProperty("forceSRGB", False)
        
        path = os.path.join(tempfile.gettempdir(), f"vmck_temp_{uuid.uuid4().hex}.png")
        
        # 'setBatchmode(True)' suppresses GUI popups during export - AI advice here, before the popups were very annoying
        doc.setBatchmode(True)
        try:
            if doc.exportImage(path, info):
                return path
            return None
        finally:
            doc.setBatchmode(False)

    def upload_texture(self):
        """Handles the logic for uploading the current canvas to the API."""
        
        # Validation
        obj_id = self.obj_id_input.text().strip()
        if not obj_id:
            QMessageBox.warning(self, "Validation Error", "Target Object UUID is missing.")
            return
        
        self.save_settings_id()
        tex_type = self.texture_type_combo.currentText()
        
        user_filename = self.filename_input.text().strip() or "unnamed_texture"
        if not user_filename.lower().endswith(".png"):
            user_filename += ".png"

        # Save canvas to disk
        temp_path = self._save_canvas_to_temp()
        if not temp_path:
            QMessageBox.critical(self, "Export Error", "Failed to export the current canvas from Krita.")
            return

        # HTTP request preparation
        try:
            with open(temp_path, 'rb') as f:
                img_data = f.read()

            url = f"{API_BASE_URL}/3Dobjects/{obj_id}/textures"
            
            # Construct multipart body manually
            form = MultipartForm()
            form.add_field('textureType', tex_type)
            # Tuple: (form_field_name, filename, data, mime_type)
            files = [('texture', user_filename, img_data, 'image/png')]
            body = form.get_body(files)

            req = urllib.request.Request(url, data=body, method='POST')
            req.add_header('Content-Type', form.content_type)
            req.add_header('Content-Length', len(body))
            req.add_header('Authorization', f'Bearer {TOKEN}')
            req.add_header('User-Agent', 'Krita-Plugin/VMCK-Bridge')

            # Send Request
            self.lbl_status.setText("Exporting...")
            self.lbl_status.setStyleSheet("color: blue;")
            # Important: Force UI update so the "Uploading..." text appears before the network freeze - again, very handy AI tip, otherwise it felt not natural and the window just froze
            QApplication.processEvents()

            with urllib.request.urlopen(req) as response:
                if response.status in [200, 201]:
                    self.lbl_status.setText("Export Complete")
                    self.lbl_status.setStyleSheet("color: green; font-weight: bold;")
                    QMessageBox.information(self, "Success", f"Asset '{user_filename}' successfully exported.")
                    
                    # Workflow improvement: Auto-switch to Import tab to see result
                    # this might not feel right, possible to change if the user doesn't like it
                    self.tabs.setCurrentIndex(1)
                    self.load_texture_list()
                else:
                    self.lbl_status.setText("Export Failed")
                    QMessageBox.warning(self, "Server Warning", f"Status code: {response.status}")

        except urllib.error.HTTPError as e:
            err_msg = e.read().decode()
            self.lbl_status.setText("API Error")
            QMessageBox.critical(self, "API Error", f"Code: {e.code}\n{err_msg}")
        except Exception as e:
            self.lbl_status.setText("Connection Error")
            QMessageBox.critical(self, "System Error", str(e))
        finally:
            # Cleanup temp file
            if os.path.exists(temp_path):
                os.remove(temp_path)

    def load_texture_list(self):
        """Fetches the list of textures for the given 3d bbject ID."""
        obj_id = self.obj_id_input.text().strip()
        if not obj_id:
            QMessageBox.warning(self, "Validation Error", "Target Object UUID is missing.")
            return
            
        self.save_settings_id()
        self.list_widget.clear()
        
        self.lbl_status.setText("Fetching data...")
        self.lbl_status.setStyleSheet("color: blue;")
        QApplication.processEvents() # Prevent UI freeze perception - same as before with export

        url = f"{API_BASE_URL}/3Dobjects/{obj_id}"
        
        try:
            req = urllib.request.Request(url)
            req.add_header('Authorization', f'Bearer {TOKEN}')
            req.add_header('Accept', 'application/json')
            
            with urllib.request.urlopen(req) as response:
                data = json.loads(response.read().decode())
                
                # Update status with object name to confirm connection
                obj_name = data.get('name', 'Unknown Object')
                self.lbl_status.setText(f"Connected: {obj_name}")
                self.lbl_status.setStyleSheet("color: green;")
                
                textures = data.get('textures', [])
                if not textures:
                    self.list_widget.addItem("No textures found on server.")
                
                # Populate ListWidget
                for t in textures:
                    t_name = t.get('filename', 'unknown')
                    # Handle API inconsistencies in field naming - very enjoyable to do
                    t_type = t.get('type') or t.get('textureType') or "?"
                    
                    # Store display text
                    item = QListWidgetItem(f"{t_name}   |   Type: {t_type.upper()}")
                    # Store the raw JSON object in UserRole for retrieval later
                    item.setData(Qt.UserRole, t)
                    self.list_widget.addItem(item)

        except urllib.error.HTTPError as e:
            self.lbl_status.setText("Connection Failed")
            self.lbl_status.setStyleSheet("color: red;")
            QMessageBox.critical(self, "API Error", f"Code: {e.code}")
        except Exception as e:
            self.lbl_status.setText("Error")
            self.lbl_status.setStyleSheet("color: red;")
            QMessageBox.critical(self, "Error", str(e))

    def download_texture(self):
        """Downloads the selected texture and opens it as a new Krita document."""
        item = self.list_widget.currentItem()
        if not item or not item.data(Qt.UserRole):
            return

        # Retrieve raw data stored in the list item
        data = item.data(Qt.UserRole)
        tex_id = data.get('id')
        filename = data.get('filename', f'texture_{tex_id}.png')
        
        if not tex_id:
            QMessageBox.warning(self, "Error", "Selected item has no ID.")
            return

        url = f"{API_BASE_URL}/textures/{tex_id}"
        
        self.lbl_status.setText("Importing...")
        QApplication.processEvents()

        try:
            req = urllib.request.Request(url)
            req.add_header('Authorization', f'Bearer {TOKEN}')
            
            # Fetch binary data
            with urllib.request.urlopen(req) as response:
                img_data = response.read()
                
            # Save to temp file
            save_path = os.path.join(tempfile.gettempdir(), filename)
            with open(save_path, 'wb') as f:
                f.write(img_data)
                
            # Open in Krita
            doc = self.app.openDocument(save_path)
            if doc:
                self.app.activeWindow().addView(doc)
                
                # Pre-fill filename field to make re-uploading easier for the user
                clean_name = filename.replace(".png", "").replace(".jpg", "")
                self.filename_input.setText(clean_name)
                
                self.lbl_status.setText("Import Complete")
                self.close()
            else:
                QMessageBox.warning(self, "Error", "Krita failed to open the downloaded file.")

        except Exception as e:
            QMessageBox.critical(self, "Download Error", str(e))


# --- Main Extension Class ---
class VmckExporter(Extension):
    """
    The entry point for the Krita Extension.
    """

    def __init__(self, parent):
        super().__init__(parent)

    def setup(self):
        pass

    def createActions(self, window):
        action = window.createAction(EXTENSION_ID, MENU_ENTRY, "tools/scripts")
        action.triggered.connect(self.action_triggered)

    def action_triggered(self):
        if not Krita.instance().activeWindow():
             return
        dialog = VmckDialog()
        dialog.exec_()


# !!! IMPORTANT !!!
# Note: Krita instantiates this class based on the .desktop file configuration.
# The filename must match the module name defined in the .desktop file.