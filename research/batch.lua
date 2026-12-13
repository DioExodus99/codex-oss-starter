-- Transport only. Each JSON code block is read and rendered as a separate page.
function CodeBlock(block)
  block.text = pandoc.write(pandoc.read(block.text, "commonmark"), "html")
  return block
end
