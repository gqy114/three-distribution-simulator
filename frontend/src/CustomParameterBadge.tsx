import type { ClassroomSettings } from "./data";
import { countModifiedParameters } from "./domain/parameterModification";
import type {
  MedicalStandardModification,
  ModificationBaseline,
} from "./domain/parameterModification";
import type { ParameterCapabilities } from "./domain/parameterCapabilities";
import type { TaxBracket } from "./domain/taxBrackets";

interface Props {
  classroom: ClassroomSettings;
  taxBrackets: readonly TaxBracket[];
  capabilities: ParameterCapabilities;
  baseline?: ModificationBaseline;
  medicalStandard?: MedicalStandardModification;
}

// 主画面的标记只认可已接入后端计算的修改，未接入设置不制造“曲线已改变”的印象。
export function CustomParameterBadge({
  classroom,
  taxBrackets,
  capabilities,
  baseline,
  medicalStandard,
}: Props) {
  const { effective } = countModifiedParameters(
    classroom,
    taxBrackets,
    capabilities,
    baseline,
    medicalStandard,
  );
  return effective > 0
    ? <span className="custom-badge" title="当前结果包含已经接入计算的课堂参数修改">含自定义参数</span>
    : null;
}
