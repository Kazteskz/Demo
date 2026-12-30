/** Короткие имена для типов API из сгенерированной schema.d.ts. Руками типы API не пишутся. */
import type { components } from './schema';

type Schemas = components['schemas'];

export type ToolInfo = Schemas['ToolInfo'];
export type ToolInput = Schemas['ToolInput'];
export type ToolParam = Schemas['ToolParam'];
export type ParamOption = Schemas['ParamOption'];
export type ToolSection = ToolInfo['section'];
export type AppMeta = Schemas['AppMeta'];
export type AgskStatus = Schemas['AgskStatus'];
export type Job = Schemas['Job'];
export type JobStatus = Schemas['JobStatus'];
export type Issue = Schemas['Issue'];
export type WorkbookPreview = Schemas['WorkbookPreview'];
export type SheetPreview = Schemas['SheetPreview'];
export type PreviewCell = Schemas['PreviewCell'];
export type CellEdit = Schemas['CellEdit'];
export type CellStyle = Schemas['CellStyle'];
