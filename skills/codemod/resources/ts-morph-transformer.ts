/**
 * skills/codemod/resources/ts-morph-transformer.ts
 *
 * High-Level TypeScript AST Codemod Transformer Template.
 * Utilizes `ts-morph` for ergonomic, high-level AST manipulation.
 *
 * Usage:
 *   npx tsx skills/codemod/resources/ts-morph-transformer.ts --target "src/**/*.ts"
 */

import { Project, SyntaxKind, type SourceFile, type InterfaceDeclaration } from 'ts-morph';
import * as path from 'path';

export interface TransformOptions {
  targetGlob?: string;
  tsConfigFilePath?: string;
  verbose?: boolean;
}

export interface TransformResult {
  totalScanned: number;
  modifiedCount: number;
  modifiedFiles: string[];
}

/**
 * Transforms matching TypeScript source files using ts-morph.
 * Example refactoring: Updates deprecated property names or batch renames symbols.
 */
export function runTransform(options: TransformOptions = {}): TransformResult {
  const targetGlob = options.targetGlob || 'src/**/*.{ts,tsx}';
  const project = new Project({
    tsConfigFilePath: options.tsConfigFilePath,
    skipAddingFilesFromTsConfig: !options.tsConfigFilePath,
  });

  if (!options.tsConfigFilePath) {
    project.addSourceFilesAtPaths(targetGlob);
  }

  const sourceFiles = project.getSourceFiles();
  let modifiedCount = 0;
  const modifiedFiles: string[] = [];

  for (const sourceFile of sourceFiles) {
    let fileModified = false;

    // Example Transformation 1: Rename deprecated interface property
    const interfaces: InterfaceDeclaration[] = sourceFile.getInterfaces();
    for (const iface of interfaces) {
      const oldProp = iface.getProperty('legacyId');
      if (oldProp) {
        oldProp.rename('id');
        fileModified = true;
      }
    }

    // Example Transformation 2: Modernize deprecated function calls
    const callExpressions = sourceFile.getDescendantsOfKind(SyntaxKind.CallExpression);
    for (const call of callExpressions) {
      const expression = call.getExpression();
      if (expression.getText() === 'oldHelperMethod') {
        expression.replaceWithText('newModernMethod');
        fileModified = true;
      }
    }

    if (fileModified) {
      sourceFile.saveSync();
      modifiedCount++;
      modifiedFiles.push(sourceFile.getFilePath());
      if (options.verbose) {
        console.log(`[ts-morph] Transformed: ${sourceFile.getFilePath()}`);
      }
    }
  }

  return {
    totalScanned: sourceFiles.length,
    modifiedCount,
    modifiedFiles,
  };
}

// CLI Execution Entrypoint
if (typeof require !== 'undefined' && require.main === module) {
  const args = process.argv.slice(2);
  let targetGlob = 'src/**/*.{ts,tsx}';
  let tsConfigFilePath: string | undefined = undefined;
  let verbose = false;

  for (let i = 0; i < args.length; i++) {
    const arg = args[i];
    if (arg === '--target' && args[i + 1]) {
      targetGlob = args[i + 1];
      i++;
    } else if (arg === '--project' && args[i + 1]) {
      tsConfigFilePath = path.resolve(args[i + 1]);
      i++;
    } else if (arg === '--verbose') {
      verbose = true;
    }
  }

  console.log(`[ts-morph] Running AST codemod on pattern: '${targetGlob}'...`);
  const result = runTransform({ targetGlob, tsConfigFilePath, verbose });
  console.log(`[ts-morph] Complete. Scanned: ${result.totalScanned}, Modified: ${result.modifiedCount} files.`);
}
