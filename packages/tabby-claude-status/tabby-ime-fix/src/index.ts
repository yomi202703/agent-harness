import { NgModule } from '@angular/core'
import { TerminalDecorator } from 'tabby-terminal'
import { IMEFixDecorator } from './decorator'

@NgModule({
    providers: [
        { provide: TerminalDecorator, useClass: IMEFixDecorator, multi: true },
    ],
})
export default class IMEFixModule {}
