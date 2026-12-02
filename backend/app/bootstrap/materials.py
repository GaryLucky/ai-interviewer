from app.modules.materials.application.library_service import MaterialService
from app.modules.materials.domain.library import MaterialLibrary
from app.modules.materials.infrastructure.parsers.unstructured import UnstructuredDocumentParser
from app.modules.materials.application.question_banks import QuestionBankService


def create_material_service(library: MaterialLibrary) -> MaterialService:
    return MaterialService(library, UnstructuredDocumentParser())


def create_question_bank_service(repository) -> QuestionBankService:
    return QuestionBankService(repository, UnstructuredDocumentParser())
