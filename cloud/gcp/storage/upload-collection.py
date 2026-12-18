
# import os
# import json
# from google.cloud import firestore

# # Inicializar cliente Firestore con credenciales de servicio
# credenciales_path = 'service_account.json'
# db = firestore.Client.from_service_account_json(credenciales_path)

# # Ruta base de la colección destino
# base_path = 'artifacts/default-app-id/quick-replies'

# # Buscar todos los archivos .json en el directorio actual
# json_files = [f for f in os.listdir('.') if f.endswith('.json') and f != 'service_account.json']

# for file_name in json_files:
#     doc_id = os.path.splitext(file_name)[0]  # ID del documento = nombre del archivo sin extensión
#     with open(file_name, 'r') as f:
#         try:
#             data = json.load(f)
#             header = data.get("header", "")
#             preguntas = data.get("preguntas", [])
#             db.document(f"{base_path}/{doc_id}").set({
#                 "header": header,
#                 "preguntas": preguntas
#             })
#             print(f"✅ Documento '{doc_id}' cargado con {len(preguntas)} preguntas en '{base_path}'")
#         except Exception as e:
#             print(f"❌ Error al procesar {file_name}: {e}")






# import os
# import json
# from google.cloud import firestore

# class FirestoreBaseRepository:
#     def __init__(self, credentials_path):
#         self.db = firestore.Client.from_service_account_json(credentials_path)
#         self.app_id = "default-app-id"

#     def get_document_reference(self, collection_path, document_id):
#         return self.db.collection(collection_path).document(document_id)

#     def set_document(self, doc_ref, data):
#         doc_ref.set(data)

#     def get_app_id(self):
#         return self.app_id

# class FirestoreDataImporter:
#     def __init__(self, firestore_repo, json_folder):
#         self.firestore_repo = firestore_repo
#         self.json_folder = json_folder
#         self.collection_path_format = "artifacts/{}/quick-replies"

#     def import_data_on_startup(self):
#         try:
#             self.import_quick_replies()
#             print("✅ Todos los archivos JSON fueron importados correctamente.")
#         except Exception as e:
#             print(f"❌ ERROR al importar datos a Firestore: {e}")

#     def import_quick_replies(self):
#         collection_path = self.collection_path_format.format(self.firestore_repo.get_app_id())
#         json_files = [f for f in os.listdir(self.json_folder) if f.endswith('.json') and f != 'service_account.json']
#         for file_name in json_files:
#             document_id = os.path.splitext(file_name)[0]
#             self.import_json(collection_path, document_id)

#     def import_json(self, collection_path, document_id):
#         file_path = os.path.join(self.json_folder, f"{document_id}.json")
#         if not os.path.exists(file_path):
#             print(f"⚠️ Archivo no encontrado: {file_path}")
#             return

#         with open(file_path, 'r', encoding='utf-8') as f:
#             data = json.load(f)
#             doc_ref = self.firestore_repo.get_document_reference(collection_path, document_id)
#             self.firestore_repo.set_document(doc_ref, data)
#             print(f"✅ Documento '{document_id}' creado o actualizado en Firestore.")

# if __name__ == "__main__":
#     credentials_path = 'service_account.json'
#     json_folder = '.'  # Raíz del repositorio

#     repo = FirestoreBaseRepository(credentials_path)
#     importer = FirestoreDataImporter(repo, json_folder)
#     importer.import_data_on_startup()






import os
import json
import requests
from google.oauth2 import service_account
from google.auth.transport.requests import Request

# Cargar credenciales
SERVICE_ACCOUNT_FILE = 'service_account.json'
SCOPES = ['https://www.googleapis.com/auth/datastore']

credentials = service_account.Credentials.from_service_account_file(
    SERVICE_ACCOUNT_FILE, scopes=SCOPES
)
credentials.refresh(Request())

# Token de acceso
access_token = credentials.token

# # Proyecto y base de datos
# project_id = "bnt-orquestador-cognitivo-dev"
# database_id = "bnt-orquestador-cognitivo-firestore-bdo-dev"  # Usa "(default)" si Firestore está correctamente configurado

# # URL base de Firestore REST API
# base_url = f"https://firestore.googleapis.com/v1/projects/{project_id}/databases/{database_id}/documents"

# # Ruta base de la colección destino
# collection_path = "artifacts/default-app-id/quick-replies"


# Proyecto y base de datos desde variables de entorno
project_id = os.environ.get("PROJECT_ID")
database_id = os.environ.get("FIRESTORE_DATABASE_ID")
collection_path = os.environ.get("FIRESTORE_COLLECTION_PATH")

# URL base de Firestore REST API
base_url = f"https://firestore.googleapis.com/v1/projects/{project_id}/databases/{database_id}/documents"



# 🔧 Función para convertir datos al formato Firestore REST API
def convert_to_firestore_fields(data):
    def convert_value(value):
        if isinstance(value, str):
            return {"stringValue": value}
        elif isinstance(value, bool):
            return {"booleanValue": value}
        elif isinstance(value, int) or isinstance(value, float):
            return {"integerValue": str(value)}
        elif isinstance(value, list):
            return {"arrayValue": {"values": [convert_value(v) for v in value]}}
        elif isinstance(value, dict):
            return {"mapValue": {"fields": convert_to_firestore_fields(value)}}
        else:
            return {"nullValue": None}

    return {key: convert_value(value) for key, value in data.items()}

# 📥 Procesar todos los archivos JSON en la raíz
json_files = [f for f in os.listdir('.') if f.endswith('.json') and f != 'service_account.json']

for file_name in json_files:
    doc_id = os.path.splitext(file_name)[0]
    with open(file_name, 'r') as f:
        try:
            data = json.load(f)
            document_data = {"fields": convert_to_firestore_fields(data)}

            url = f"{base_url}/{collection_path}/{doc_id}"
            headers = {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json"
            }

            response = requests.patch(url, headers=headers, data=json.dumps(document_data))

            if response.status_code == 200:
                print(f"✅ Documento '{doc_id}' creado o actualizado exitosamente.")
            else:
                print(f"❌ Error al procesar {file_name}: {response.status_code} - {response.text}")
        except Exception as e:
            print(f"❌ Error al procesar {file_name}: {e}")
