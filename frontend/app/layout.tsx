import type {ReactNode} from 'react';
import './globals.css';
export const metadata={title:'OmniWorkspace',description:'Multi-cloud workspace proof of concept'};
export default function Layout({children}:{children:ReactNode}){return <html lang="en"><body>{children}</body></html>}
