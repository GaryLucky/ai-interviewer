from pathlib import Path
from app.core.exceptions import InvalidRequestError, NotFoundError
from app.application.ports.question_banks import QuestionBankSnapshot, QuestionDocumentSnapshot
from app.modules.materials.domain.question_bank import BankRepository, QuestionBank, BankDocument
from app.modules.materials.domain.extraction import DocumentParser


class QuestionBankService:
    def __init__(self, repository: BankRepository, parser: DocumentParser):
        self._repo, self._parser = repository, parser

    @staticmethod
    def _title(title):
        title = title.strip()
        if not title or len(title) > 120 or "\x00" in title:
            raise InvalidRequestError("八股集名称应为1至120个有效字符。")
        return title

    def create(self, title):
        bank = QuestionBank(title=self._title(title))
        self._repo.create(bank)
        return bank

    def list(self):
        return self._repo.list()

    def get(self, bank_id):
        bank = self._repo.get(bank_id)
        if bank is None:
            raise NotFoundError("八股集不存在或已删除，请重新选择。")
        return bank

    def rename(self, bank_id, title):
        if not self._repo.rename(bank_id, self._title(title)):
            raise NotFoundError("八股集不存在或已删除。")
        return self.get(bank_id)

    def upload(self, bank_id, data, filename):
        self.get(bank_id)
        filename = Path(filename.replace("\\", "/")).name[:255].replace("\x00", "")
        result = self._parser.parse(data, filename)
        if result.is_empty or len(result.text) > 200_000:
            raise InvalidRequestError("文档未提取到文字或内容超过20万字，请使用含文字的文件。")
        document = BankDocument(bank_id=bank_id, filename=filename, text=result.text)
        self._repo.add_document(document, data)
        return document, result.warnings

    def delete(self, bank_id):
        if not self._repo.delete(bank_id):
            raise NotFoundError("八股集不存在或已删除。")

    def delete_document(self, bank_id, document_id):
        if not self._repo.delete_document(bank_id, document_id):
            raise NotFoundError("这份文档不存在或不属于当前八股集。")

    def snapshot(self, bank_id):
        bank = self.get(bank_id)
        if not bank.documents:
            raise InvalidRequestError("所选八股集没有文档，请先上传文档，或选择大模型生成。")
        return QuestionBankSnapshot(id=bank.id, title=bank.title, documents=[
            QuestionDocumentSnapshot(id=d.id, filename=d.filename, text=d.text) for d in bank.documents
        ])
