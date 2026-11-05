/**
 * skills/codemod/resources/native-ts-transformer.ts
 *
 * Zero-Dependency Native TypeScript Compiler API Codemod Transformer Template.
 * Uses official `typescript` compiler AST visitors without third-party wrapper dependencies.
 */

// Usage:
//   npx tsx skills/codemod/resources/native-ts-transformer.ts --target "src/**/*.ts"

import * as ts from 'typescript';
import * as fs from 'fs';
import * as path from 'path';

export interface NativeTransformOptions {
  targetGlob?: string;
  files?: string[];
  verbose?: boolean;
}

export interface NativeTransformResult {
  totalScanned: number;
  modifiedCount: number;
  modifiedFiles: string[];
}

/**
 * Custom TypeScript AST Transformer Factory.
 * Example transformation: Renames identifier references matching an old symbol.
 */
export function createIdentifierRenameTransformer(
  oldName: string,
  newName: string,
  onModified?: () => void
): ts.TransformerFactory<ts.SourceFile> {
  return (context: ts.TransformationContext) => {
    const visitor: ts.Visitor = (node: ts.Node): ts.Node => {
      if (ts.isIdentifier(node) && node.text === oldName) {
        if (onModified) {
          onModified();
        }
        return context.factory.createIdentifier(newName);
      }
      return ts.visitEachChild(node, visitor, context);
    };

    return (sourceFile: ts.SourceFile): ts.SourceFile => {
      const visited = ts.visitNode(sourceFile, visitor);
      if (!ts.isSourceFile(visited)) {
        throw new Error(`Expected ts.SourceFile from node visitor, received node kind: ${visited.kind}`);
      }
      return visited;
    };
  };
}

/**
 * Scans and transforms target TypeScript files using the native TypeScript compiler API.
 */
export function runNativeTransform(options: NativeTransformOptions = {}): NativeTransformResult {
  const targetFiles: string[] = options.files || [];
  let modifiedCount = 0;
  const modifiedFiles: string[] = [];
  const printer = ts.createPrinter({ newLine: ts.NewLineKind.LineFeed });

  for (const filePath of targetFiles) {
    if (!fs.existsSync(filePath)) {
      continue;
    }

    const fileContent = fs.readFileSync(filePath, 'utf-8');
    const sourceFile = ts.createSourceFile(
      filePath,
      fileContent,
      ts.ScriptTarget.Latest,
      true
    );

    let wasModified = false;
    const transformer = createIdentifierRenameTransformer('legacyId', 'id', () => {
      wasModified = true;
    });

    const transformationResult = ts.transform(sourceFile, [transformer]);
    const transformedSourceFile = transformationResult.transformed[0];

    if (wasModified && transformedSourceFile) {
      const output = printer.printFile(transformedSourceFile);
      fs.writeFileSync(filePath, output, 'utf-8');
      modifiedCount++;
      modifiedFiles.push(filePath);
      if (options.verbose) {
        console.log(`[native-ts] Transformed: ${filePath}`);
      }
    }

    transformationResult.dispose();
  }

  return {
    totalScanned: targetFiles.length,
    modifiedCount,
    modifiedFiles,
  };
}

// CLI Execution Entrypoint
if (typeof require !== 'undefined' && require.main === module) {
  const args = process.argv.slice(2);
  const targetFiles: string[] = [];
  let verbose = false;

  for (let i = 0; i < args.length; i++) {
    const arg = args[i];
    if (arg === '--target' && args[i + 1]) {
      targetFiles.push(path.resolve(args[i + 1]));
      i++;
    } else if (arg === '--verbose') {
      verbose = true;
    } else if (!arg.startsWith('--')) {
      targetFiles.push(path.resolve(arg));
    }
  }

  console.log(`[native-ts] Running AST transform across ${targetFiles.length} file(s)...`);
  const result = runNativeTransform({ files: targetFiles, verbose });
  console.log(`[native-ts] Complete. Scanned: ${result.totalScanned}, Modified: ${result.modifiedCount} files.`);
}
