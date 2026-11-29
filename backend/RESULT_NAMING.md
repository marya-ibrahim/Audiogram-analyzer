# أسماء حقول التصنيف عند انتهاء الجلسة

عند انتهاء الجلسة (`session_complete: true`) كان الرد يحتوي `air_classification` فقط، حتى في الجلسة **العظمية**. فكان يحمل تصنيف عتبات العظمي تحت اسم "هوائي"، وهذا مضلل.

## الآن
| الحقل | جلسة هوائية | جلسة عظمية |
|---|---|---|
| `classification` | تصنيف الهوائي | تصنيف العظمي |
| `bone_classification` | — | تصنيف العظمي |
| `air_classification` | تصنيف الهوائي | تصنيف العظمي ⚠️ |
| `session_type` | `"air"` | `"bone"` |

- **`classification` هو الحقل الموصى به**، فهو دائماً تصنيف هذه الجلسة، أياً كان نوعها.
- `air_classification` بقي كما هو تماماً، **فقط للتوافق** مع الواجهة الحالية، حتى لا تتعطل.

## لفريق الواجهة
في `TestScreen.js` (دالة `finishTest`) يكفي تعديل سطر واحد:
```js
const classification = result.classification || result.air_classification || {};
```
بعد أن تنتقل الواجهة إلى `classification`، يمكن حذف `air_classification` من الباك إند.
