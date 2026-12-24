/** @odoo-module **/

import { Many2OneField, many2OneField } from "@web/views/fields/many2one/many2one_field";
import { registry } from "@web/core/registry";

export class CateringMenuMany2OneField extends Many2OneField {
    get Many2XAutocompleteProps() {
        return {
            ...super.Many2XAutocompleteProps,
            searchLimit: 80,
        };
    }
}

export const cateringMenuMany2OneField = {
    ...many2OneField,
    component: CateringMenuMany2OneField,
};

registry.category("fields").add("catering_menu_many2one", cateringMenuMany2OneField);
