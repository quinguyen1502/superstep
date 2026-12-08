from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from ..core.dataset_filters import MAX_FILTER_VALUES, tree_rules
from ..core.dataset_formula import MAX_SOURCE
from ..core.dataset_types import COLUMN_KEY_PATTERN, MAX_COLUMNS, CellValue, ColumnKind, DatasetValue, FilterOperator, SummaryFunction

ColumnKey = Annotated[str, Field(pattern=COLUMN_KEY_PATTERN)]
Label = Annotated[str, Field(min_length=1, max_length=120)]
Option = Annotated[str, Field(min_length=1, max_length=120)]
DatasetId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]


class DatasetFormula(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    version: Literal[1] = 1
    expression: Annotated[str, Field(min_length=1, max_length=MAX_SOURCE)]


class DatasetFieldContract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    key: ColumnKey
    kind: ColumnKind
    required: bool = False
    unique: bool = False
    default: DatasetValue = None
    options: list[Option] = Field(default_factory=list, max_length=100)
    formula: DatasetFormula | None = None


class DatasetColumnRules(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    min_length: int | None = None
    max_length: int | None = None
    min: int | float | str | None = None
    max: int | float | str | None = None
    integer: bool | None = None
    domains: list[Annotated[str, Field(min_length=1, max_length=253)]] | None = Field(default=None, max_length=100)


class DatasetColumnFormat(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    decimals: int | None = Field(default=None, ge=0, le=12)
    thousands: bool | None = None
    style: Literal["decimal", "percent", "currency"] | None = None
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")] | None = None
    date_style: Literal["short", "medium", "long", "iso"] | None = None


class DatasetRelationDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    target_dataset_id: DatasetId
    display_key: ColumnKey


class DatasetColumnIn(DatasetFieldContract):
    kind: Literal[ColumnKind, "relation"]
    label: Label
    relation: DatasetRelationDefinition | None = None
    validation_rules: DatasetColumnRules | None = None
    display_format: DatasetColumnFormat | None = None

class DatasetConnectedColumn(DatasetFieldContract):
    kind: Literal[ColumnKind, "relation"]
    relation: DatasetRelationDefinition | None = None
    validation_rules: DatasetColumnRules | None = None


class DatasetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: Label
    description: str | None = Field(default=None, max_length=2_000)
    team_id: str | None = Field(default=None, min_length=1, max_length=100)
    columns: list[DatasetColumnIn] = Field(default_factory=list, max_length=MAX_COLUMNS)


class DatasetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: Label
    description: str | None = Field(default=None, max_length=2_000)
    revision: int = Field(ge=1)


class DatasetOwnerUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    user_id: str = Field(min_length=1, max_length=100)
    revision: int = Field(ge=1)


class DatasetColumnUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    column: DatasetColumnIn
    revision: int = Field(ge=1)


class DatasetRelationLink(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    target_row_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
    revision: int = Field(ge=1)
    schema_revision: int = Field(ge=1)


RowValues = Annotated[dict[ColumnKey, DatasetValue], Field(max_length=100)]


class DatasetFormulaPreview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    revision: int = Field(ge=1)
    column: DatasetColumnIn
    row_id: str | None = Field(default=None, min_length=1, max_length=100)
    sample: RowValues = Field(default_factory=dict)

    @model_validator(mode="after")
    def one_input(self):
        if self.row_id is not None and self.sample:
            raise ValueError("Choose a row or sample values")
        return self


class DatasetRowIn(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    values: RowValues
    schema_revision: int | None = Field(default=None, ge=1)


class DatasetRowUpdate(DatasetRowIn):
    revision: int = Field(ge=1)


class DatasetRowUpsert(DatasetRowIn):
    key: ColumnKey


class DatasetFilter(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    field: ColumnKey
    op: FilterOperator
    value: CellValue = None


class DatasetBatchRow(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    id: Annotated[str, Field(min_length=1, max_length=100)]
    revision: int = Field(ge=1)
    values: RowValues

    @field_validator("values")
    @classmethod
    def nonempty(cls, values):
        if not values:
            raise ValueError("Each batch row needs at least one cell")
        return values


class DatasetBatchUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    schema_revision: int = Field(ge=1)
    rows: list[DatasetBatchRow] = Field(default_factory=list, max_length=100)
    append: list[RowValues] = Field(default_factory=list, max_length=100)
    remove: dict[Annotated[str, Field(min_length=1, max_length=100)], Annotated[int, Field(ge=1)]] = Field(default_factory=dict, max_length=100)

    @model_validator(mode="after")
    def batch_limits(self):
        if self.remove and self.append:
            raise ValueError("Remove applies only to a separate revert batch")
        if not 1 <= len(self.rows) + len(self.append) + len(self.remove) <= 100:
            raise ValueError("A batch must contain between 1 and 100 rows")
        if sum(len(row.values) for row in self.rows) + sum(map(len, self.append)) > 500:
            raise ValueError("A batch can contain at most 500 cells")
        if len({row.id for row in self.rows}) != len(self.rows) or any(row.id in self.remove for row in self.rows):
            raise ValueError("Each row may appear once in a batch")
        return self


class DatasetSort(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    field: ColumnKey
    descending: bool = False


class DatasetRowQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    filters: list[DatasetFilter] = Field(default_factory=list, max_length=12)
    filter_mode: Literal["and", "or"] = "and"
    fields: list[ColumnKey] | None = Field(default=None, max_length=100)
    search: str | None = Field(default=None, max_length=120)
    sort: ColumnKey | None = None
    descending: bool = False
    sorts: list[DatasetSort] | None = Field(default=None, max_length=12)
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=25_000)



class DatasetQueryFilter(DatasetFilter):
    value: CellValue | Annotated[list[CellValue], Field(max_length=MAX_FILTER_VALUES)] = None


class DatasetFilterRule(DatasetQueryFilter):
    type: Literal["rule"]


class DatasetFilterGroup(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal["group"]
    conjunction: Literal["and", "or"]
    children: 'list[Annotated[DatasetFilterRule | DatasetFilterGroup, Field(discriminator="type")]]'


class DatasetFilterQuery(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    filter_mode: Literal["and", "or"] = "and"
    search: str | None = Field(default=None, max_length=120)
    filters: list[DatasetQueryFilter] = Field(default_factory=list, max_length=12)
    filter_tree: DatasetFilterGroup | None = None

    @field_validator("filter_tree", mode="before")
    @classmethod
    def bound_tree(cls, tree):
        if tree is not None:
            for _ in tree_rules(tree):
                pass
        return tree

    @model_validator(mode="after")
    def choose_filter_form(self):
        if self.filter_tree is not None and {"filters", "filter_mode"} & self.model_fields_set:
            raise ValueError("Use either filter_tree or flat filters")
        return self


class DatasetGroupedRowQuery(DatasetFilterQuery, DatasetRowQuery):
    pass


class DatasetSummaryQuery(DatasetFilterQuery):
    summaries: dict[ColumnKey, SummaryFunction] = Field(min_length=1, max_length=100)


class DatasetAggregateQuery(DatasetSummaryQuery):
    group_by: ColumnKey | None = None


class DatasetGroupsQuery(DatasetFilterQuery):
    group_by: ColumnKey
    summaries: dict[ColumnKey, SummaryFunction] = Field(default_factory=dict, max_length=100)
    offset: int = Field(default=0, ge=0, le=25_000)
    limit: int = Field(default=50, ge=1, le=100)


class DatasetGroupRowsQuery(DatasetGroupedRowQuery):
    group_by: ColumnKey
    group: CellValue


DatasetPermission = Literal["read", "write", "read_write"]


class DatasetGrantInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    permission: DatasetPermission
    allow_delete: bool = False


class DatasetTokenInput(DatasetGrantInput):
    name: Annotated[str, Field(min_length=1, max_length=80)]



class DatasetRelationCredential(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    dataset_id: DatasetId
    token: SecretStr = Field(min_length=1, max_length=100)


class DatasetConnectedInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    version: Literal[1]
    operation: Literal["find_rows", "aggregate_rows", "get_row", "insert_row", "upsert_row", "delete_row"]
    columns: list[DatasetConnectedColumn] = Field(min_length=1, max_length=100)
    fields: list[ColumnKey] = Field(max_length=100)  # empty only for Insert and Upsert: identifiers only
    arguments: dict = Field(default_factory=dict, max_length=10)
    operation_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_.:-]{1,128}$")
    relation_credentials: list[DatasetRelationCredential] = Field(default_factory=list, max_length=100)


class DatasetCsvInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str = Field(max_length=1_048_576)
    dataset_id: str | None = Field(default=None, min_length=1, max_length=100)
    schema_revision: int | None = Field(default=None, ge=1)
    create: DatasetCreate | None = None
    mapping: list[ColumnKey | None] | None = Field(default=None, max_length=100)
